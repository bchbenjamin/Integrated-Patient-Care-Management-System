from fastapi import APIRouter, Request, Form, HTTPException
import os
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.core.db import fetch_one, fetch_all, execute_query
import app.services.google_health as gh
from app.services.workflow_validation import parse_future_appointment_slot

import httpx
from app.services.medicine_lookup import search_medicines_rxnorm

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.post("/update_health_condition")
async def update_health_condition(request: Request, condition: str = Form(...)):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login")
    condition = condition.strip()
    if not condition or len(condition) > 500:
        raise HTTPException(
            status_code=422, detail="Health condition text must be between 1 and 500 characters."
        )
    patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user["id"],))
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    execute_query("UPDATE patients SET health_condition = %s WHERE id = %s", (condition, patient["id"]))
    return RedirectResponse("/patient_dashboard", status_code=303)


@router.post("/update_preferences")
async def update_preferences(request: Request, preferences: str = Form(...)):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login")
    preferences = preferences.strip()
    if len(preferences) > 1000:
        raise HTTPException(status_code=422, detail="Preferences must be 1,000 characters or fewer.")
    patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user["id"],))
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    execute_query("UPDATE patients SET preferences = %s WHERE id = %s", (preferences, patient["id"]))
    return RedirectResponse("/patient_dashboard", status_code=303)


@router.get("/patient_dashboard", response_class=HTMLResponse)
async def patient_dashboard_page(request: Request):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login")

    patient = fetch_one("SELECT * FROM patients WHERE user_id = %s", (user["id"],))
    appointments = fetch_all(
        """
        SELECT a.*, d.qualification, u.full_name as doctor_name, s.name as specialty
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        JOIN users u ON d.user_id = u.id
        JOIN specialties s ON d.specialty_id = s.id
        WHERE a.patient_id = %s
        ORDER BY a.appointment_date, a.appointment_time
    """,
        (patient["id"],),
    )

    prescriptions = fetch_all(
        """
        SELECT p.*, u.full_name as doctor_name,
               (SELECT COUNT(*) FROM medication_logs l WHERE l.prescription_id = p.id AND l.date_taken = CURRENT_DATE) as taken_today
        FROM prescriptions p
        JOIN doctors d ON p.doctor_id = d.id
        JOIN users u ON d.user_id = u.id
        WHERE p.patient_id = %s
    """,
        (patient["id"],),
    )

    import json

    def date_handler(obj):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        else:
            return str(obj)

    json_appointments = json.dumps(appointments, default=date_handler)

    # Integrations
    gh_token_row = fetch_one(
        "SELECT access_token FROM user_integrations WHERE user_id = %s AND provider = 'google_health'",
        (user["id"],),
    )
    health_metrics = {}
    if gh_token_row:
        health_metrics = await gh.get_health_summary(gh_token_row["access_token"])

    recent_activities = {}

    return templates.TemplateResponse(
        request=request,
        name="patient_dashboard.html",
        context={
            "request": request,
            "user": user,
            "patient": patient,
            "appointments": appointments,
            "json_appointments": json_appointments,
            "prescriptions": prescriptions,
            "health_metrics": health_metrics,
            "recent_activities": recent_activities,
        },
    )


@router.get("/doctor_dashboard", response_class=HTMLResponse)
async def doctor_dashboard_page(request: Request):
    user = request.session.get("user")
    if not user or user["role"] != "doctor":
        return RedirectResponse("/login")

    doctor = fetch_one(
        "SELECT d.*, s.name as specialty FROM doctors d JOIN specialties s ON d.specialty_id = s.id WHERE user_id = %s",
        (user["id"],),
    )
    appointments = fetch_all(
        """
        SELECT a.*, p.date_of_birth, p.gender, p.blood_group, p.health_condition, u.full_name as patient_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON p.user_id = u.id
        WHERE a.doctor_id = %s
        ORDER BY a.appointment_date, a.appointment_time
    """,
        (doctor["id"],),
    )

    prescriptions = fetch_all(
        """
        SELECT p.*, u.full_name as patient_name
        FROM prescriptions p
        JOIN patients pt ON p.patient_id = pt.id
        JOIN users u ON pt.user_id = u.id
        WHERE p.doctor_id = %s
    """,
        (doctor["id"],),
    )

    # Also fetch all patients for the doctor to prescribe to
    my_patients = fetch_all(
        """
        SELECT DISTINCT p.id, u.full_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON p.user_id = u.id
        WHERE a.doctor_id = %s
    """,
        (doctor["id"],),
    )

    import json

    def date_handler(obj):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        else:
            return str(obj)

    json_appointments = json.dumps(appointments, default=date_handler)

    return templates.TemplateResponse(
        request=request,
        name="doctor_dashboard.html",
        context={
            "request": request,
            "user": user,
            "doctor": doctor,
            "appointments": appointments,
            "json_appointments": json_appointments,
            "prescriptions": prescriptions,
            "my_patients": my_patients,
        },
    )


@router.get("/admin_dashboard", response_class=HTMLResponse)
async def admin_dashboard_page(request: Request):
    user = request.session.get("user")
    if not user or user["role"] != "admin":
        return RedirectResponse("/login")

    stats = {
        "patients": fetch_one("SELECT COUNT(*) as c FROM patients")["c"],
        "doctors": fetch_one("SELECT COUNT(*) as c FROM doctors")["c"],
        "appointments": fetch_one("SELECT COUNT(*) as c FROM appointments")["c"],
    }

    users = fetch_all("SELECT * FROM users ORDER BY id DESC LIMIT 10")
    specialties = fetch_all("SELECT * FROM specialties")
    doctors = fetch_all(
        "SELECT d.*, u.full_name, u.email, s.name as specialty FROM doctors d JOIN users u ON d.user_id = u.id JOIN specialties s ON d.specialty_id = s.id"
    )

    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={
            "request": request,
            "user": user,
            "stats": stats,
            "users": users,
            "specialties": specialties,
            "doctors": doctors,
            "doctor_created": request.query_params.get("doctor_created") == "1",
            "doctor_error": request.query_params.get("doctor_error"),
        },
    )


@router.post("/admin/add_doctor")
async def add_doctor(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    specialty_id: int = Form(...),
    experience_years: int = Form(...),
    initial_password: str = Form(...),
):
    user = request.session.get("user")
    if not user or user["role"] != "admin":
        return RedirectResponse("/login", status_code=303)
    from app.core.auth import create_doctor
    import re

    full_name, email = full_name.strip(), email.strip().lower()
    if not full_name or len(full_name) > 120:
        return RedirectResponse("/admin_dashboard?doctor_error=invalid_name", status_code=303)
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return RedirectResponse("/admin_dashboard?doctor_error=invalid_email", status_code=303)
    if not 0 <= experience_years <= 70:
        return RedirectResponse("/admin_dashboard?doctor_error=invalid_experience", status_code=303)
    if not fetch_one("SELECT id FROM specialties WHERE id=%s", (specialty_id,)):
        return RedirectResponse("/admin_dashboard?doctor_error=invalid_specialty", status_code=303)
    success, message = create_doctor(
        email, initial_password, full_name, specialty_id=specialty_id, experience_years=experience_years
    )
    if not success:
        code = "duplicate_email" if "already exists" in message.lower() else "invalid_password"
        return RedirectResponse(f"/admin_dashboard?doctor_error={code}", status_code=303)
    return RedirectResponse("/admin_dashboard?doctor_created=1", status_code=303)


@router.post("/update_availability")
async def update_availability(request: Request, availability: str = Form(...)):
    availability = availability.strip()
    if not availability or len(availability) > 100:
        raise HTTPException(status_code=422, detail="Availability must be 1-100 characters.")
    user = request.session.get("user")
    if user and user["role"] == "doctor":
        execute_query("UPDATE doctors SET availability = %s WHERE user_id = %s", (availability, user["id"]))
    return RedirectResponse("/doctor_dashboard", status_code=303)


@router.post("/update_appointment")
async def update_appointment(request: Request, id: int = Form(...), status: str = Form(...)):
    if status not in {"scheduled", "completed", "cancelled"}:
        raise HTTPException(status_code=422, detail="Invalid appointment status.")
    user = request.session.get("user")
    if user and user["role"] == "doctor":
        # Ensure the appointment actually belongs to this doctor
        doctor = fetch_one("SELECT id FROM doctors WHERE user_id = %s", (user["id"],))
        if doctor:
            execute_query(
                "UPDATE appointments SET status = %s WHERE id = %s AND doctor_id = %s",
                (status, id, doctor["id"]),
            )
    return RedirectResponse("/doctor_dashboard", status_code=303)


@router.get("/book", response_class=HTMLResponse)
async def book_page(request: Request):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login")
    specialties = fetch_all("SELECT * FROM specialties")
    doctors = fetch_all(
        "SELECT d.id, u.full_name, s.name as specialty FROM doctors d JOIN users u ON d.user_id = u.id JOIN specialties s ON d.specialty_id = s.id"
    )
    return templates.TemplateResponse(
        request=request,
        name="book.html",
        context={"request": request, "user": user, "specialties": specialties, "doctors": doctors},
    )


@router.post("/book")
async def process_booking(
    request: Request,
    doctor_id: int = Form(...),
    date: str = Form(...),
    time: str = Form(...),
    reason: str = Form(...),
):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        raise HTTPException(status_code=403, detail="Only patients can book appointments.")
    patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user["id"],))
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    if not fetch_one("SELECT id FROM doctors WHERE id = %s", (doctor_id,)):
        raise HTTPException(status_code=404, detail="Selected doctor was not found.")
    reason = reason.strip()
    if not reason or len(reason) > 250:
        raise HTTPException(
            status_code=422, detail="Appointment reason must be between 1 and 250 characters."
        )
    try:
        appointment_date, appointment_time = parse_future_appointment_slot(date, time)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    doctor_conflict = fetch_one(
        "SELECT id FROM appointments WHERE doctor_id=%s AND appointment_date=%s AND appointment_time=%s AND status='scheduled' LIMIT 1",
        (doctor_id, appointment_date, appointment_time),
    )
    patient_conflict = fetch_one(
        "SELECT id FROM appointments WHERE patient_id=%s AND appointment_date=%s AND appointment_time=%s AND status='scheduled' LIMIT 1",
        (patient["id"], appointment_date, appointment_time),
    )
    if doctor_conflict or patient_conflict:
        raise HTTPException(status_code=409, detail="That appointment slot is no longer available.")
    execute_query(
        "INSERT INTO appointments (patient_id, doctor_id, appointment_date, appointment_time, status, reason) VALUES (%s, %s, %s, %s, 'scheduled', %s)",
        (patient["id"], doctor_id, appointment_date, appointment_time, reason),
    )
    return RedirectResponse("/patient_dashboard", status_code=303)


@router.get("/calendar", response_class=HTMLResponse)
async def calendar_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")

    import json

    def date_handler(obj):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        return str(obj)

    appointments = []
    doctors = []

    if user["role"] == "patient":
        patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user["id"],))
        if patient:
            appointments = fetch_all(
                """
                SELECT a.*, u.full_name as doctor_name 
                FROM appointments a
                JOIN doctors d ON a.doctor_id = d.id
                JOIN users u ON d.user_id = u.id
                WHERE a.patient_id = %s
            """,
                (patient["id"],),
            )
        doctors = fetch_all(
            "SELECT d.id, u.full_name, s.name as specialty FROM doctors d JOIN users u ON d.user_id = u.id JOIN specialties s ON d.specialty_id = s.id"
        )
    elif user["role"] == "doctor":
        doctor = fetch_one("SELECT id FROM doctors WHERE user_id = %s", (user["id"],))
        if doctor:
            appointments = fetch_all(
                """
                SELECT a.*, u.full_name as patient_name 
                FROM appointments a
                JOIN patients p ON a.patient_id = p.id
                JOIN users u ON p.user_id = u.id
                WHERE a.doctor_id = %s
            """,
                (doctor["id"],),
            )

    json_appointments = json.dumps(appointments, default=date_handler)

    return templates.TemplateResponse(
        request=request,
        name="calendar_standalone.html",
        context={
            "request": request,
            "user": user,
            "json_appointments": json_appointments,
            "doctors": doctors,
        },
    )


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")

    user_integrations = fetch_all("SELECT provider FROM user_integrations WHERE user_id = %s", (user["id"],))
    active_integrations = {row["provider"]: True for row in user_integrations}
    integrations = {
        "google_calendar": active_integrations.get("google_calendar", False),
        "google_health": active_integrations.get("google_health", False),
    }

    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={"request": request, "user": user, "integrations": integrations},
    )


@router.post("/settings")
async def update_settings(request: Request, full_name: str = Form(...), phone: str = Form(None)):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    execute_query("UPDATE users SET full_name = %s, phone = %s WHERE id = %s", (full_name, phone, user["id"]))
    user["full_name"] = full_name
    user["phone"] = phone
    request.session["user"] = user
    return RedirectResponse(f"/{user['role']}_dashboard", status_code=303)


@router.get("/api/medicines/search")
async def search_medicines_api(q: str = ""):
    if not q or len(q) < 2:
        return []
    return await search_medicines_rxnorm(q)


@router.get("/api/medicines/detail")
async def medicine_detail_api(name: str = ""):
    if not name or len(name) < 2:
        return []
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"https://api.fda.gov/drug/label.json?search=openfda.brand_name:{name}*&limit=10"
            )
            if resp.status_code == 200:
                data = resp.json()
                results = []
                for item in data.get("results", []):
                    brand = item.get("openfda", {}).get("brand_name")
                    if brand and brand[0] not in results:
                        results.append(brand[0])
                return results
    except Exception:
        pass
    return []


@router.post("/api/medication/log")
async def log_medication(request: Request, prescription_id: int = Form(...)):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login")

    import datetime
    from zoneinfo import ZoneInfo

    now = datetime.datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata")))
    owned_prescription = fetch_one(
        """SELECT pr.id, pr.start_date, pr.end_date
           FROM prescriptions pr
           JOIN patients p ON p.id = pr.patient_id
           WHERE pr.id = %s AND p.user_id = %s""",
        (prescription_id, user["id"]),
    )
    if not owned_prescription:
        raise HTTPException(status_code=403, detail="Not authorized to log this prescription.")
    if (owned_prescription.get("start_date") and now.date() < owned_prescription["start_date"]) or (
        owned_prescription.get("end_date") and now.date() > owned_prescription["end_date"]
    ):
        raise HTTPException(status_code=422, detail="This prescription is not active today.")

    # Check if already logged for today, after verifying ownership.
    existing = fetch_one(
        "SELECT id FROM medication_logs WHERE prescription_id = %s AND date_taken = %s",
        (prescription_id, now.date()),
    )
    if existing:
        return RedirectResponse("/patient_dashboard", status_code=303)

    try:
        execute_query(
            "INSERT INTO medication_logs (prescription_id, date_taken, time_taken) VALUES (%s, %s, %s)",
            (prescription_id, now.date(), now.time()),
        )
    except Exception:
        pass  # Probably duplicate for today
    return RedirectResponse("/patient_dashboard", status_code=303)


@router.post("/api/medication/log_doctor")
async def log_medication_doctor(
    request: Request, prescription_id: int = Form(...), date_taken: str = Form(...)
):
    user = request.session.get("user")
    if not user or user["role"] != "doctor":
        return RedirectResponse("/login")

    import datetime
    from zoneinfo import ZoneInfo

    doctor = fetch_one(
        """SELECT pr.id, pr.start_date, pr.end_date
           FROM prescriptions pr
           JOIN doctors d ON d.id = pr.doctor_id
           WHERE pr.id = %s AND d.user_id = %s""",
        (prescription_id, user["id"]),
    )
    if not doctor:
        raise HTTPException(status_code=403, detail="Not authorized to log this prescription.")
    try:
        parsed_date = datetime.date.fromisoformat(date_taken)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Date must use YYYY-MM-DD format.") from exc
    now = datetime.datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata")))
    if parsed_date > now.date():
        raise HTTPException(status_code=422, detail="Medication cannot be logged for a future date.")
    if (doctor.get("start_date") and parsed_date < doctor["start_date"]) or (
        doctor.get("end_date") and parsed_date > doctor["end_date"]
    ):
        raise HTTPException(status_code=422, detail="Date is outside the prescription period.")
    execute_query(
        "INSERT INTO medication_logs (prescription_id, date_taken, time_taken) VALUES (%s, %s, %s)",
        (prescription_id, parsed_date, now.time()),
    )
    return RedirectResponse("/doctor_dashboard", status_code=303)


@router.post("/patient/preferences")
async def update_patient_preferences(request: Request, preferences: str = Form(...)):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login")
    preferences = preferences.strip()
    if len(preferences) > 1000:
        raise HTTPException(status_code=422, detail="Preferences must be 1,000 characters or fewer.")
    patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user["id"],))
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    execute_query("UPDATE patients SET preferences = %s WHERE id = %s", (preferences, patient["id"]))
    return RedirectResponse("/patient_dashboard", status_code=303)


@router.get("/cart")
async def cart_page(request: Request):
    if not request.session.get("user"):
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse("/pharmacy", status_code=303)


@router.post("/patient/checkout")
async def process_checkout(request: Request):
    raise HTTPException(status_code=410, detail="Ordering and payment are not part of this demo.")
