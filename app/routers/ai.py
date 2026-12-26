import json
import os
import re
import uuid
from fastapi import APIRouter, Request, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from langchain_core.tools import tool
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from app.core.db import fetch_all, fetch_one
from app.services.ocr_service import process_uploaded_file
from app.services.llm_service import get_chat_model, is_chat_model_enabled
from app.services.ai_protocol import make_ui_action, extract_ui_action, tool_result_for_model
from app.services.tool_registry import ToolRegistry
from app.services.workflow_validation import (
    parse_future_appointment_slot,
    validate_appointment_source,
    validate_prescription_fields,
)
from app.services.medical_safety import (
    PATIENT_SAFE_REPLY,
    PATIENT_SCOPE_REPLY,
    is_patient_admin_request,
    is_patient_clinical_advice_request,
    contains_unsafe_patient_medical_output,
)
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

# --- AI Tool Classes ---


def normalize_tool_calls(ai_message):
    """Normalize native OpenAI calls and Qwen <tool_call> text into LangChain calls."""
    calls = getattr(ai_message, "tool_calls", None) or []
    if calls:
        return calls
    content = ai_message.content
    if not isinstance(content, str):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    normalized = []
    for match in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", content, re.S):
        try:
            item = json.loads(match.group(1))
            args = item.get("arguments", item.get("parameters", {}))
            if isinstance(args, str):
                args = json.loads(args)
            if isinstance(item.get("name"), str) and isinstance(args, dict):
                normalized.append(
                    {
                        "name": item["name"],
                        "args": args,
                        "id": f"qwen-{uuid.uuid4().hex}",
                        "type": "tool_call",
                    }
                )
        except (TypeError, ValueError):
            continue
    return normalized


class PatientAITools:
    @staticmethod
    @tool
    def get_specialties() -> str:
        """Get a list of all medical specialties available in the clinic."""
        specs = fetch_all("SELECT id, name, description FROM specialties")
        if not specs:
            return "No specialties found."
        return "\n".join([f"ID: {s['id']} | Name: {s['name']} - {s['description']}" for s in specs])

    @staticmethod
    @tool
    def get_doctors_by_specialty(specialty_id: int) -> str:
        """Find all doctors available for a specific specialty ID."""
        docs = fetch_all(
            "SELECT d.id, u.full_name, d.qualification FROM doctors d JOIN users u ON d.user_id = u.id WHERE d.specialty_id = %s",
            (specialty_id,),
        )
        if not docs:
            return f"No doctors found for specialty ID {specialty_id}."
        return "\n".join(
            [f"Doc ID: {d['id']} | Name: {d['full_name']} | Qual: {d['qualification']}" for d in docs]
        )

    @staticmethod
    @tool
    def get_my_appointments(patient_id: int, upcoming_only: bool = True) -> str:
        """Retrieve appointments belonging only to the authenticated patient."""
        import json

        query = """SELECT a.appointment_date, a.appointment_time, a.status, a.reason,
                   u.full_name AS doctor_name, s.name AS specialty
                   FROM appointments a JOIN doctors d ON a.doctor_id=d.id
                   JOIN users u ON d.user_id=u.id LEFT JOIN specialties s ON d.specialty_id=s.id
                   WHERE a.patient_id=%s"""
        params = (patient_id,)
        if upcoming_only:
            from datetime import datetime
            from zoneinfo import ZoneInfo

            today = datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))).date()
            query += " AND a.appointment_date >= %s"
            params = (patient_id, today)
        query += " ORDER BY a.appointment_date DESC, a.appointment_time DESC LIMIT 20"
        rows = fetch_all(query, params)
        return json.dumps(
            [
                {
                    key: value.isoformat() if hasattr(value, "isoformat") else value
                    for key, value in row.items()
                }
                for row in rows
            ],
            default=str,
        )

    @staticmethod
    @tool
    def get_my_prescriptions(patient_id: int) -> str:
        """Retrieve prescription fields recorded for the authenticated patient; do not interpret or alter them."""
        import json

        rows = fetch_all(
            """SELECT medicine_name, dosage, frequency, duration_days, schedule_type,
                      dose_times, interval_hours, start_date, end_date, created_at
               FROM prescriptions WHERE patient_id=%s ORDER BY created_at DESC LIMIT 20""",
            (patient_id,),
        )
        return json.dumps(
            [
                {
                    key: value.isoformat() if hasattr(value, "isoformat") else value
                    for key, value in row.items()
                }
                for row in rows
            ],
            default=str,
        )

    @staticmethod
    @tool
    def draft_appointment(
        patient_id: int, doctor_id: int, date: str, time: str, reason: str = "General consultation"
    ) -> str:
        """Draft an appointment from a patient-authorized doctor, future YYYY-MM-DD date and HH:MM time."""

        if not reason.strip() or len(reason.strip()) > 250:
            return "Error: Provide an appointment reason of at most 250 characters."
        try:
            appointment_date, appointment_time = parse_future_appointment_slot(date, time)
        except ValueError as exc:
            return f"Error: {exc}"
        if not fetch_one("SELECT id FROM patients WHERE id = %s", (patient_id,)):
            return "Error: Patient profile does not exist."
        doc = fetch_one(
            "SELECT u.full_name FROM doctors d JOIN users u ON d.user_id = u.id WHERE d.id = %s",
            (doctor_id,),
        )
        if not doc:
            return "Error: The selected doctor does not exist."
        payload = {
            "doctor_id": doctor_id,
            "doctor_name": doc["full_name"],
            "date": appointment_date.isoformat(),
            "time": appointment_time.strftime("%H:%M"),
            "reason": reason.strip(),
        }
        return make_ui_action("appointment_confirmation", payload)

    @staticmethod
    @tool
    def update_health_condition(patient_id: int, new_condition: str) -> str:
        """Draft an update to the patient's recorded health condition or symptoms."""

        payload = {"patient_id": patient_id, "new_condition": new_condition}
        return make_ui_action("condition_update_confirmation", payload)

    @staticmethod
    @tool
    def update_preferences(patient_id: int, new_preferences: str) -> str:
        """Draft an update to the patient's recorded preferences (e.g., preferred doctor, time, language)."""

        payload = {"patient_id": patient_id, "new_preferences": new_preferences}
        return make_ui_action("preferences_update_confirmation", payload)


patient_tools = [
    PatientAITools.get_specialties,
    PatientAITools.get_doctors_by_specialty,
    PatientAITools.get_my_appointments,
    PatientAITools.get_my_prescriptions,
    PatientAITools.draft_appointment,
    PatientAITools.update_health_condition,
    PatientAITools.update_preferences,
]

# --- Routes ---


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


templates = Jinja2Templates(directory="templates")


@router.get("/chat_view", response_class=HTMLResponse)
async def chat_view_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse(
        request=request, name="chat_page.html", context={"request": request, "user": user}
    )


@router.post("/chat")
async def chat_endpoint(request: Request, payload: ChatRequest):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        raise HTTPException(status_code=403, detail="Unauthorized")

    if is_patient_clinical_advice_request(payload.query):
        return {"reply": PATIENT_SAFE_REPLY, "reload": False}
    if not is_patient_admin_request(payload.query):
        return {"reply": PATIENT_SCOPE_REPLY, "reload": False}

    patient = fetch_one(
        "SELECT id, preferences FROM patients WHERE user_id = %s",
        (user["id"],),
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found")

    booking_verb = re.search(
        r"(^|[^a-z])(book|booking|schedule|make|create|arrange|want|need)([^a-z]|$)", payload.query, re.I
    )
    booking_context = re.search(
        r"(^|[^a-z])(appointment|consultation|visit|doctor)([^a-z]|$)", payload.query, re.I
    ) or re.search(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", payload.query)
    if booking_verb and booking_context:
        doctors = fetch_all("SELECT d.id, u.full_name FROM doctors d JOIN users u ON d.user_id = u.id")
        normal_query = re.sub(r"[^a-z0-9]", "", payload.query.lower())
        doctor = next(
            (item for item in doctors if re.sub(r"[^a-z0-9]", "", item["full_name"].lower()) in normal_query),
            None,
        )
        date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", payload.query)
        time_match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", payload.query)
        if not doctor:
            names = ", ".join(item["full_name"] for item in doctors[:12])
            return {
                "reply": "Please choose a doctor by their full name" + (f": {names}." if names else "."),
                "reload": False,
            }
        if not date_match or not time_match:
            return {
                "reply": "Please provide the appointment date in YYYY-MM-DD format and time in 24-hour HH:MM format. I won't guess either value.",
                "reload": False,
            }
        requested_time = time_match.group(0)
        if len(requested_time.split(":", 1)[0]) == 1:
            requested_time = "0" + requested_time
        draft = PatientAITools.draft_appointment.invoke(
            {
                "patient_id": patient["id"],
                "doctor_id": doctor["id"],
                "date": date_match.group(1),
                "time": requested_time,
                "reason": "General consultation",
            }
        )
        action = extract_ui_action(draft)
        if action:
            return {"reply": "Here is your appointment draft. Review the details and confirm below:", "reload": False, "ui_actions": [action]}
        return {"reply": draft, "reload": False, "ui_actions": []}

    query_lower = payload.query.lower()
    if re.search(r"(^|[^a-z])(cancel|modify|change|reschedule)([^a-z]|$)", query_lower):
        return {
            "reply": "I can show your recorded appointments or draft a new one, but changing and cancelling appointments is not available in this demo.",
            "reload": False,
        }

    if re.search(r"(^|[^a-z])(prescriptions?|medications?|medicines?)([^a-z]|$)", query_lower):
        import json

        raw = PatientAITools.get_my_prescriptions.invoke({"patient_id": patient["id"]})
        try:
            records = json.loads(raw)
        except (TypeError, ValueError):
            records = []
        if not records:
            reply = "There are no prescriptions recorded on your patient profile."
        else:
            lines = ["Your recorded prescriptions (read-only):"]
            for record in records[:20]:
                medicine = str(record.get("medicine_name") or "Medicine")
                dosage = str(record.get("dosage") or "Dosage not recorded")
                frequency = str(record.get("frequency") or "Frequency not recorded")
                lines.append(f"- {medicine}: {dosage}; {frequency}.")
            lines.append("This is a copy of your record, not medical advice.")
            reply = chr(10).join(lines)
        return {"reply": reply, "reload": False}

    if re.search(r"(^|[^a-z])(appointments?|visits?)([^a-z]|$)", query_lower):
        import json

        upcoming = not bool(re.search(r"(^|[^a-z])(past|previous|history|all)([^a-z]|$)", query_lower))
        raw = PatientAITools.get_my_appointments.invoke(
            {"patient_id": patient["id"], "upcoming_only": upcoming}
        )
        try:
            records = json.loads(raw)
        except (TypeError, ValueError):
            records = []
        if not records:
            reply = "There are no matching appointments recorded on your patient profile."
        else:
            lines = ["Your recorded appointments (read-only):"]
            for record in records[:20]:
                date = str(record.get("appointment_date") or "Date not recorded")
                time = str(record.get("appointment_time") or "Time not recorded")
                doctor = str(record.get("doctor_name") or "Doctor not recorded")
                status = str(record.get("status") or "Status not recorded")
                lines.append(f"- {date} at {time} with {doctor} — {status}.")
            reply = chr(10).join(lines)
        return {"reply": reply, "reload": False}

    if not is_chat_model_enabled():
        return {
            "reply": "The local AI assistant is temporarily disabled while its safety checks are completed. You can still view your recorded appointments and prescriptions or draft an appointment with explicit doctor, date and time details.",
            "reload": False,
        }

    llm_patient_with_tools = get_chat_model().bind_tools(AI_TOOL_REGISTRY.tools_for("patient"))

    from datetime import datetime
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))).date().isoformat()
    prefs = patient.get("preferences") or "No preferences recorded yet."

    sys_msg = SystemMessage(
        content=f"""
You are the AI Clinical Assistant for Ease Health.
You are helping the patient: {user["full_name"]}
Their internal Patient ID is: {patient["id"]}
Their recorded preferences: {prefs}
Today's Date: {today}

CRITICAL RULES:
- You may ask a FEW follow-ups (e.g., preferred time or doctor) to be helpful. 
- If required booking details are missing, ask a concise follow-up. Never invent a date, time, doctor or patient preference. Do not create a draft until the patient has supplied or explicitly accepted the required details.
- Use the `draft_appointment` tool to create the appointment proposal.
- DO NOT tell the user that you have successfully booked their appointment. You MUST tell them that you have "drafted" it and that they need to click the confirm button.
- Learn from the user! If they state a preference (e.g., "I like morning appointments", "I prefer Dr. Smith"), use the `update_preferences` tool to save it.
- NEVER output raw JSON, tool arguments, database IDs, or internal identifiers to the user.
- Confirmation forms are rendered separately by the application. Never copy tool JSON into your reply.
- A prepared form is only a draft; do not claim a booking or record update until the user submits it.
"""
    )

    messages = [sys_msg, HumanMessage(content=payload.query)]

    # Bounded agent loop; only trusted server tools can create UI actions.
    ui_actions = []
    try:
        for _ in range(5):
            ai_msg = llm_patient_with_tools.invoke(messages)
            tool_calls = normalize_tool_calls(ai_msg)
            if tool_calls and not getattr(ai_msg, "tool_calls", None):
                ai_msg = AIMessage(
                    content=re.sub(
                        r"<tool_call>.*?</tool_call>", "", str(ai_msg.content), flags=re.S
                    ).strip(),
                    tool_calls=tool_calls,
                )
            messages.append(ai_msg)

            if not tool_calls:
                reload = "**RELOAD**" in ai_msg.content
                reply = ai_msg.content.replace("**RELOAD**", "").strip()
                if contains_unsafe_patient_medical_output(reply):
                    reply = PATIENT_SAFE_REPLY
                    reload = False
                return {"reply": reply, "reload": reload, "ui_actions": ui_actions}

            # Execute tools
            for tool_call in tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]
                if not AI_TOOL_REGISTRY.allows("patient", tool_name):
                    return {"reply": "That action is not available for this account.", "reload": False, "ui_actions": []}

                tool_res = ""
                if tool_name == "get_specialties":
                    tool_res = PatientAITools.get_specialties.invoke(tool_args)
                elif tool_name == "get_doctors_by_specialty":
                    tool_res = PatientAITools.get_doctors_by_specialty.invoke(tool_args)
                elif tool_name == "get_my_appointments":
                    tool_args["patient_id"] = patient["id"]
                    tool_res = PatientAITools.get_my_appointments.invoke(tool_args)
                elif tool_name == "get_my_prescriptions":
                    tool_args["patient_id"] = patient["id"]
                    tool_res = PatientAITools.get_my_prescriptions.invoke(tool_args)
                elif tool_name == "draft_appointment":
                    doctor = fetch_one(
                        "SELECT u.full_name FROM doctors d JOIN users u ON d.user_id = u.id WHERE d.id = %s",
                        (tool_args.get("doctor_id"),),
                    )
                    if not doctor:
                        return {"reply": "Please choose an existing doctor by full name.", "reload": False}
                    try:
                        validate_appointment_source(
                            payload.query,
                            doctor["full_name"],
                            tool_args.get("date", ""),
                            tool_args.get("time", ""),
                        )
                    except ValueError as exc:
                        return {"reply": str(exc), "reload": False}
                    tool_args["patient_id"] = patient["id"]
                    tool_res = PatientAITools.draft_appointment.invoke(tool_args)
                elif tool_name == "update_health_condition":
                    tool_args["patient_id"] = patient["id"]
                    tool_res = PatientAITools.update_health_condition.invoke(tool_args)
                elif tool_name == "update_preferences":
                    tool_args["patient_id"] = patient["id"]
                    tool_res = PatientAITools.update_preferences.invoke(tool_args)
                else:
                    return {"reply": "That action is not available in this demo.", "reload": False}

                action = extract_ui_action(tool_res)
                if action:
                    ui_actions.append(action)
                messages.append(ToolMessage(
                    content=tool_result_for_model(tool_res, action),
                    tool_call_id=tool_call["id"],
                ))

        return {
            "reply": "I'm sorry, I encountered an error while processing your request. Please try again later."
        }
    except Exception:
        logger.exception("Patient AI request failed")
        return {
            "reply": "The assistant is temporarily unavailable. Please try again shortly.",
            "reload": False,
        }


class DoctorAITools:
    @staticmethod
    @tool
    def get_patient_record(patient_id: int, doctor_id: int) -> str:
        """Retrieve an assigned patient's recorded demographics, appointments and prescriptions."""
        import json

        assigned = fetch_one(
            "SELECT id FROM appointments WHERE patient_id=%s AND doctor_id=%s AND status IN ('scheduled','completed') LIMIT 1",
            (patient_id, doctor_id),
        )
        if not assigned:
            return "Error: Patient is not assigned to this doctor."
        patient = fetch_one(
            "SELECT p.id, u.full_name, p.date_of_birth, p.gender, p.blood_group, p.health_condition FROM patients p JOIN users u ON p.user_id=u.id WHERE p.id=%s",
            (patient_id,),
        )
        appointments = fetch_all(
            "SELECT appointment_date, appointment_time, status, reason FROM appointments WHERE patient_id=%s AND doctor_id=%s ORDER BY appointment_date DESC LIMIT 10",
            (patient_id, doctor_id),
        )
        prescriptions = fetch_all(
            "SELECT medicine_name, dosage, frequency, duration_days, schedule_type, dose_times, interval_hours, start_date, end_date, created_at FROM prescriptions WHERE patient_id=%s AND doctor_id=%s ORDER BY created_at DESC LIMIT 10",
            (patient_id, doctor_id),
        )

        def serialize(rows):
            return [
                {
                    key: value.isoformat() if hasattr(value, "isoformat") else value
                    for key, value in row.items()
                }
                for row in rows
            ]

        patient_data = {
            key: value.isoformat() if hasattr(value, "isoformat") else value for key, value in patient.items()
        }
        return json.dumps(
            {
                "patient": patient_data,
                "appointments": serialize(appointments),
                "prescriptions": serialize(prescriptions),
            },
            default=str,
        )

    @staticmethod
    @tool
    def draft_prescription_ai(
        patient_id: int,
        doctor_id: int,
        medicine_name: str,
        dosage: str,
        frequency: str,
        duration_days: int,
        schedule_type: str = "fixed_times",
        dose_times: str = "",
        interval_hours: int = 0,
        notes: str = "",
    ) -> str:
        """Draft a prescription from exact clinician-entered values; never invent medicine or schedule details."""

        try:
            times, interval = validate_prescription_fields(
                medicine_name,
                dosage,
                frequency,
                duration_days,
                schedule_type,
                dose_times,
                interval_hours if interval_hours else None,
                notes,
            )
        except (TypeError, ValueError) as exc:
            return f"Error: {exc}"
        patient = fetch_one(
            "SELECT u.full_name FROM patients p JOIN users u ON p.user_id = u.id WHERE p.id = %s",
            (patient_id,),
        )
        if not patient:
            return "Error: Patient profile does not exist."
        appointment = fetch_one(
            "SELECT id FROM appointments WHERE patient_id = %s AND doctor_id = %s AND status IN ('scheduled', 'completed') LIMIT 1",
            (patient_id, doctor_id),
        )
        if not appointment:
            return "Error: Patient is not assigned to this doctor."
        payload = {
            "patient_id": patient_id,
            "patient_name": patient["full_name"],
            "medicine_name": medicine_name.strip(),
            "dosage": dosage.strip(),
            "frequency": frequency.strip(),
            "duration_days": int(duration_days),
            "schedule_type": schedule_type,
            "dose_times": ",".join(times) if times else "",
            "interval_hours": interval or "",
            "notes": notes,
        }
        return make_ui_action("prescription_confirmation", payload)


doctor_tools = [DoctorAITools.get_patient_record, DoctorAITools.draft_prescription_ai]

# A tool must be registered for a role before it is advertised to the model or
# accepted by the server-side dispatcher. MCP integrations can be added here
# later without changing the chat/UI protocol.
AI_TOOL_REGISTRY = ToolRegistry({"patient": patient_tools, "doctor": doctor_tools})


@router.post("/doctor_chat")
async def doctor_chat_endpoint(request: Request, payload: ChatRequest):
    user = request.session.get("user")
    if not user or user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Unauthorized")

    if not is_chat_model_enabled():
        return {
            "reply": "The local AI assistant is temporarily disabled while its safety checks are completed. Use the standard patient-record and prescription forms for now.",
            "reload": False,
        }

    doctor = fetch_one("SELECT id FROM doctors WHERE user_id = %s", (user["id"],))
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor profile not found")

    llm_doctor_with_tools = get_chat_model().bind_tools(AI_TOOL_REGISTRY.tools_for("doctor"))

    patients = fetch_all(
        """
        SELECT DISTINCT p.id, u.full_name 
        FROM patients p
        JOIN users u ON p.user_id = u.id
        JOIN appointments a ON a.patient_id = p.id
        WHERE a.doctor_id = %s
    """,
        (doctor["id"],),
    )
    patient_list_str = (
        "\n".join([f"- {p['full_name']} (Patient ID: {p['id']})" for p in patients])
        if patients
        else "No patients currently assigned."
    )

    sys_msg = SystemMessage(
        content=f"""
You are the AI Clinical Assistant for Ease Health.
You are helping the doctor: {user["full_name"]}
Their internal Doctor ID is: {doctor["id"]}

The doctor's current patients are:
{patient_list_str}

CRITICAL RULES:
- Your job is to assist them in prescribing medications or retrieving patient info.
- When the doctor asks to prescribe medication to a patient, use their Patient ID from the list above.
- Use `get_patient_record` to retrieve assigned patient facts and `draft_prescription_ai` to draft a prescription. (Always use the doctor's internal Doctor ID {doctor["id"]}).
- DO NOT tell the doctor that you have successfully prescribed the medication. You MUST tell them that you have "drafted" it and that they need to click the confirm button.
- NEVER output raw JSON, tool arguments, database IDs, or pipe-separated lists to the doctor. Format data naturally.
- Confirmation forms are rendered separately by the application. Never copy tool JSON into your reply.
- A prescription draft is not prescribed until the doctor submits the form.
"""
    )

    messages = [sys_msg, HumanMessage(content=payload.query)]

    try:
        for _ in range(5):
            ai_msg = llm_doctor_with_tools.invoke(messages)
            tool_calls = normalize_tool_calls(ai_msg)
            if tool_calls and not getattr(ai_msg, "tool_calls", None):
                ai_msg = AIMessage(
                    content=re.sub(
                        r"<tool_call>.*?</tool_call>", "", str(ai_msg.content), flags=re.S
                    ).strip(),
                    tool_calls=tool_calls,
                )
            messages.append(ai_msg)

            if not tool_calls:
                return {
                    "reply": "I can retrieve records for assigned patients when you identify them by full name. For prescription drafts, provide the assigned patient's name, exact medicine, dosage, frequency, duration and explicit schedule. I will not recommend or infer treatment.",
                    "reload": False,
                }

            for tool_call in tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]
                if not AI_TOOL_REGISTRY.allows("doctor", tool_name):
                    return {"reply": "That action is not available for this account.", "reload": False, "ui_actions": []}
                if tool_name == "get_patient_record":
                    patient_id = int(tool_args.get("patient_id", 0))
                    assigned = next((item for item in patients if int(item["id"]) == patient_id), None)
                    normal_query = re.sub(r"[^a-z0-9]", "", payload.query.lower())
                    if (
                        not assigned
                        or re.sub(r"[^a-z0-9]", "", assigned["full_name"].lower()) not in normal_query
                    ):
                        return {
                            "reply": "Please identify the assigned patient by their full name. I won't select a patient on your behalf.",
                            "reload": False,
                        }
                    tool_args["doctor_id"] = doctor["id"]
                    tool_res = DoctorAITools.get_patient_record.invoke(tool_args)
                    messages.append(ToolMessage(content=tool_res, tool_call_id=tool_call["id"]))
                    continue
                if tool_name != "draft_prescription_ai":
                    return {"reply": "That action is not available.", "reload": False}
                patient_id = int(tool_args.get("patient_id", 0))
                assigned = next((item for item in patients if int(item["id"]) == patient_id), None)
                normal_query = re.sub(r"[^a-z0-9]", "", payload.query.lower())
                if (
                    not assigned
                    or re.sub(r"[^a-z0-9]", "", assigned["full_name"].lower()) not in normal_query
                ):
                    return {
                        "reply": "Please identify the assigned patient by their full name in your message. I won't select a patient on your behalf.",
                        "reload": False,
                    }
                required_values = [
                    tool_args.get("medicine_name", ""),
                    tool_args.get("dosage", ""),
                    tool_args.get("frequency", ""),
                ]
                if any(
                    not value or re.sub(r"[^a-z0-9]", "", str(value).lower()) not in normal_query
                    for value in required_values
                ):
                    return {
                        "reply": "Please state the exact medicine name, dosage and frequency in your own message. I won't infer or complete these fields.",
                        "reload": False,
                    }
                duration = str(tool_args.get("duration_days", ""))
                if not duration or not re.search(rf"\b{re.escape(duration)}\s*days?\b", payload.query, re.I):
                    return {
                        "reply": "Please state the exact treatment duration in days. I won't infer it.",
                        "reload": False,
                    }
                schedule_type = tool_args.get("schedule_type", "fixed_times")
                if schedule_type == "fixed_times":
                    times = [
                        value.strip()
                        for value in str(tool_args.get("dose_times", "")).split(",")
                        if value.strip()
                    ]
                    if not times or any(value not in payload.query for value in times):
                        return {
                            "reply": "Please state the exact administration time or times (HH:MM) in your own message. I won't assume a schedule.",
                            "reload": False,
                        }
                elif schedule_type == "interval":
                    interval = str(tool_args.get("interval_hours", ""))
                    if not interval or not re.search(
                        rf"\b{re.escape(interval)}\s*(?:hours?|hrs?)\b", payload.query, re.I
                    ):
                        return {
                            "reply": "Please state the exact interval in hours in your own message. I won't assume a schedule.",
                            "reload": False,
                        }
                else:
                    return {
                        "reply": "Please provide an explicit supported prescription schedule.",
                        "reload": False,
                    }
                tool_args["doctor_id"] = doctor["id"]
                tool_res = DoctorAITools.draft_prescription_ai.invoke(tool_args)
                action = extract_ui_action(tool_res)
                if action:
                    return {
                        "reply": "Here is the prescription draft for your review. Confirm only after checking every field:",
                        "reload": False,
                        "ui_actions": [action],
                    }
                return {"reply": tool_res, "reload": False, "ui_actions": []}

        return {"reply": "Error processing request.", "reload": False}
    except Exception:
        logger.exception("Doctor AI request failed")
        return {
            "reply": "The assistant is temporarily unavailable. Please try again shortly.",
            "reload": False,
        }


@router.post("/ocr")
async def ocr_endpoint(request: Request, file: UploadFile = File(...)):
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=403, detail="Unauthorized")

    max_bytes = int(os.getenv("MAX_UPLOAD_BYTES", str(12 * 1024 * 1024)))
    file_bytes = await file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail="File exceeds the upload size limit.")
    try:
        extracted_text = process_uploaded_file(file_bytes, file.filename or "upload", file.content_type or "")
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    if (
        not extracted_text
        or extracted_text.startswith("OCR Error")
        or extracted_text.startswith("PDF Extraction Error")
    ):
        return {
            "extracted_text": "",
            "reply": "I couldn't read the text from that file. Please make sure it's a clear image or PDF.",
        }

    if not extracted_text.strip():
        return {
            "extracted_text": "",
            "reply": "No readable text was found. Please upload a clearer image.",
            "review_required": True,
        }

    reply = (
        "This is an unverified OCR transcription, not a prescription or medical instruction. "
        "Handwriting recognition can misread medicine names, strengths, decimal points and doses. "
        "Compare every word and number with the original and ask the prescriber or pharmacist to "
        "verify it before acting. Unclear text must remain unclear."
    )
    return {"extracted_text": extracted_text, "reply": reply, "review_required": True}
