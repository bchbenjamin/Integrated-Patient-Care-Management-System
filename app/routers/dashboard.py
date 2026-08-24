from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.core.db import fetch_one, fetch_all, execute_query
import app.services.google_health as gh

router = APIRouter()
templates = Jinja2Templates(directory="templates")

@router.post("/update_health_condition")
async def update_health_condition(request: Request, condition: str = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
    execute_query("UPDATE patients SET health_condition = %s WHERE user_id = %s", (condition, user['id']))
    return RedirectResponse("/patient_dashboard", status_code=303)

@router.post("/update_preferences")
async def update_preferences(request: Request, preferences: str = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
    execute_query("UPDATE patients SET preferences = %s WHERE user_id = %s", (preferences, user['id']))
    return RedirectResponse("/patient_dashboard", status_code=303)

@router.get("/patient_dashboard", response_class=HTMLResponse)
async def patient_dashboard_page(request: Request):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
    
    patient = fetch_one("SELECT * FROM patients WHERE user_id = %s", (user['id'],))
    appointments = fetch_all("""
        SELECT a.*, d.qualification, u.full_name as doctor_name, s.name as specialty
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        JOIN users u ON d.user_id = u.id
        JOIN specialties s ON d.specialty_id = s.id
        WHERE a.patient_id = %s
        ORDER BY a.appointment_date, a.appointment_time
    """, (patient['id'],))
    
    prescriptions = fetch_all("""
        SELECT p.*, u.full_name as doctor_name,
               (SELECT COUNT(*) FROM medication_logs l WHERE l.prescription_id = p.id AND l.date_taken = CURDATE()) as taken_today
        FROM prescriptions p
        JOIN doctors d ON p.doctor_id = d.id
        JOIN users u ON d.user_id = u.id
        WHERE p.patient_id = %s
    """, (patient['id'],))
    
    import json
    def date_handler(obj):
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        else:
            return str(obj)
            
    json_appointments = json.dumps(appointments, default=date_handler)
    
    # Integrations
    gh_token_row = fetch_one("SELECT access_token FROM user_integrations WHERE user_id = %s AND provider = 'google_health'", (user['id'],))
    health_metrics = {}
    if gh_token_row:
        health_metrics = await gh.get_health_summary(gh_token_row['access_token'])
        
    recent_activities = {}
    
    return templates.TemplateResponse(request=request, name="patient_dashboard.html", context={
        "request": request, 
        "user": user,
        "patient": patient,
        "appointments": appointments,
        "json_appointments": json_appointments,
        "prescriptions": prescriptions,
        "health_metrics": health_metrics,
        "recent_activities": recent_activities
    })

@router.get("/doctor_dashboard", response_class=HTMLResponse)
async def doctor_dashboard_page(request: Request):
    user = request.session.get("user")
    if not user or user['role'] != 'doctor':
        return RedirectResponse("/login")
    
    doctor = fetch_one("SELECT d.*, s.name as specialty FROM doctors d JOIN specialties s ON d.specialty_id = s.id WHERE user_id = %s", (user['id'],))
    appointments = fetch_all("""
        SELECT a.*, p.date_of_birth, p.gender, p.blood_group, p.health_condition, u.full_name as patient_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON p.user_id = u.id
        WHERE a.doctor_id = %s
        ORDER BY a.appointment_date, a.appointment_time
    """, (doctor['id'],))
    
    prescriptions = fetch_all("""
        SELECT p.*, u.full_name as patient_name
        FROM prescriptions p
        JOIN patients pt ON p.patient_id = pt.id
        JOIN users u ON pt.user_id = u.id
        WHERE p.doctor_id = %s
    """, (doctor['id'],))
    
    # Also fetch all patients for the doctor to prescribe to
    my_patients = fetch_all("""
        SELECT DISTINCT p.id, u.full_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users u ON p.user_id = u.id
        WHERE a.doctor_id = %s
    """, (doctor['id'],))
    
    import json
    def date_handler(obj):
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        else:
            return str(obj)
            
    json_appointments = json.dumps(appointments, default=date_handler)
    
    return templates.TemplateResponse(request=request, name="doctor_dashboard.html", context={
        "request": request, 
        "user": user,
        "doctor": doctor,
        "appointments": appointments,
        "json_appointments": json_appointments,
        "prescriptions": prescriptions,
        "my_patients": my_patients
    })

@router.get("/admin_dashboard", response_class=HTMLResponse)
async def admin_dashboard_page(request: Request):
    user = request.session.get("user")
    if not user or user['role'] != 'admin':
        return RedirectResponse("/login")
    
    stats = {
        "patients": fetch_one("SELECT COUNT(*) as c FROM patients")['c'],
        "doctors": fetch_one("SELECT COUNT(*) as c FROM doctors")['c'],
        "appointments": fetch_one("SELECT COUNT(*) as c FROM appointments")['c']
    }
    
    users = fetch_all("SELECT * FROM users ORDER BY id DESC LIMIT 10")
    specialties = fetch_all("SELECT * FROM specialties")
    doctors = fetch_all("SELECT d.*, u.full_name, u.email, s.name as specialty FROM doctors d JOIN users u ON d.user_id = u.id JOIN specialties s ON d.specialty_id = s.id")
    
    return templates.TemplateResponse(request=request, name="admin_dashboard.html", context={
        "request": request, 
        "user": user,
        "stats": stats,
        "users": users,
        "specialties": specialties,
        "doctors": doctors
    })

@router.post("/admin/add_doctor")
async def add_doctor(request: Request, full_name: str = Form(...), email: str = Form(...), specialty_id: int = Form(...), experience_years: int = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'admin':
        return RedirectResponse("/login")
    
    # Generate a secure reset token
    import secrets
    import string
    from datetime import datetime, timedelta
    from app.services.email_service import send_doctor_invite_email
    
    # Insert user with a dummy password
    dummy_pwd = "CHANGE_ME" + secrets.token_hex(8)
    try:
        execute_query("INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'doctor')", (full_name, email, dummy_pwd))
        new_user = fetch_one("SELECT id FROM users WHERE email = %s", (email,))
        
        # Insert doctor
        execute_query("INSERT INTO doctors (user_id, specialty_id, experience_years) VALUES (%s, %s, %s)", (new_user['id'], specialty_id, experience_years))
        
        # Generate token (in a real app, save this to a reset_tokens table, here we just pass it)
        reset_token = secrets.token_urlsafe(32)
        
        # Send Email
        send_doctor_invite_email(email, full_name, reset_token)
    except Exception as e:
        print(f"Error adding doctor: {e}")
        pass
        
    return RedirectResponse("/admin_dashboard", status_code=303)

@router.post("/admin/mark_order_collected")
async def mark_order_collected(request: Request, email: str = Form(...), name: str = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'admin':
        return RedirectResponse("/login")
    
    from app.services.email_service import send_medicine_collected_email
    try:
        send_medicine_collected_email(email, name)
    except Exception as e:
        print(f"Error sending email: {e}")
        pass
    
    return RedirectResponse("/admin_dashboard", status_code=303)

@router.post("/update_availability")
async def update_availability(request: Request, availability: str = Form(...)):
    user = request.session.get("user")
    if user and user['role'] == 'doctor':
        execute_query("UPDATE doctors SET availability = %s WHERE user_id = %s", (availability, user['id']))
    return RedirectResponse("/doctor_dashboard", status_code=303)

@router.post("/update_appointment")
async def update_appointment(request: Request, id: int = Form(...), status: str = Form(...)):
    user = request.session.get("user")
    if user and user['role'] == 'doctor':
        # Ensure the appointment actually belongs to this doctor
        doctor = fetch_one("SELECT id FROM doctors WHERE user_id = %s", (user['id'],))
        if doctor:
            execute_query("UPDATE appointments SET status = %s WHERE id = %s AND doctor_id = %s", (status, id, doctor['id']))
    return RedirectResponse("/doctor_dashboard", status_code=303)

@router.get("/book", response_class=HTMLResponse)
async def book_page(request: Request):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
    specialties = fetch_all("SELECT * FROM specialties")
    doctors = fetch_all("SELECT d.id, u.full_name, s.name as specialty FROM doctors d JOIN users u ON d.user_id = u.id JOIN specialties s ON d.specialty_id = s.id")
    return templates.TemplateResponse(request=request, name="book.html", context={"request": request, "user": user, "specialties": specialties, "doctors": doctors})

@router.post("/book")
async def process_booking(request: Request, doctor_id: int = Form(...), date: str = Form(...), time: str = Form(...), reason: str = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
    patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user['id'],))
    execute_query(
        "INSERT INTO appointments (patient_id, doctor_id, appointment_date, appointment_time, status, reason) VALUES (%s, %s, %s, %s, 'scheduled', %s)",
        (patient['id'], doctor_id, date, time, reason)
    )
    return RedirectResponse("/patient_dashboard", status_code=303)

@router.get("/calendar", response_class=HTMLResponse)
async def calendar_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    
    import json
    def date_handler(obj):
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        return str(obj)

    appointments = []
    doctors = []
    
    if user['role'] == 'patient':
        patient = fetch_one("SELECT id FROM patients WHERE user_id = %s", (user['id'],))
        if patient:
            appointments = fetch_all("""
                SELECT a.*, u.full_name as doctor_name 
                FROM appointments a
                JOIN doctors d ON a.doctor_id = d.id
                JOIN users u ON d.user_id = u.id
                WHERE a.patient_id = %s
            """, (patient['id'],))
        doctors = fetch_all("SELECT d.id, u.full_name, s.name as specialty FROM doctors d JOIN users u ON d.user_id = u.id JOIN specialties s ON d.specialty_id = s.id")
    elif user['role'] == 'doctor':
        doctor = fetch_one("SELECT id FROM doctors WHERE user_id = %s", (user['id'],))
        if doctor:
            appointments = fetch_all("""
                SELECT a.*, u.full_name as patient_name 
                FROM appointments a
                JOIN patients p ON a.patient_id = p.id
                JOIN users u ON p.user_id = u.id
                WHERE a.doctor_id = %s
            """, (doctor['id'],))

    json_appointments = json.dumps(appointments, default=date_handler)
    
    return templates.TemplateResponse(request=request, name="calendar_standalone.html", context={
        "request": request, 
        "user": user,
        "json_appointments": json_appointments,
        "doctors": doctors
    })

@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
        
    user_integrations = fetch_all("SELECT provider FROM user_integrations WHERE user_id = %s", (user['id'],))
    active_integrations = {row['provider']: True for row in user_integrations}
    integrations = {
        "google_calendar": active_integrations.get("google_calendar", False),
        "google_health": active_integrations.get("google_health", False),
    }
        
    return templates.TemplateResponse(request=request, name="settings.html", context={"request": request, "user": user, "integrations": integrations})

@router.post("/settings")
async def update_settings(request: Request, full_name: str = Form(...), phone: str = Form(None)):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    execute_query("UPDATE users SET full_name = %s, phone = %s WHERE id = %s", (full_name, phone, user['id']))
    user['full_name'] = full_name
    user['phone'] = phone
    request.session["user"] = user
    return RedirectResponse(f"/{user['role']}_dashboard", status_code=303)

import httpx
from app.services.medicine_lookup import search_medicines_rxnorm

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
            resp = await client.get(f"https://api.fda.gov/drug/label.json?search=openfda.brand_name:{name}*&limit=10")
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

@router.post("/api/prescribe")
async def prescribe_medication(
    request: Request,
    patient_id: int = Form(...),
    medicine_name: str = Form(...),
    dosage: str = Form(...),
    frequency: str = Form(...),
    duration_days: int = Form(...)
):
    user = request.session.get("user")
    if not user or user['role'] != 'doctor':
        return RedirectResponse("/login")
        
    doctor = fetch_one("SELECT id FROM doctors WHERE user_id = %s", (user['id'],))
    
    appt = fetch_one("SELECT id FROM appointments WHERE patient_id = %s AND doctor_id = %s AND status = 'scheduled'", (patient_id, doctor['id']))
    if not appt:
        return RedirectResponse("/doctor_dashboard?error=no_active_appointment", status_code=303)

    execute_query(
        "INSERT INTO prescriptions (patient_id, doctor_id, medicine_name, dosage, frequency, duration_days) VALUES (%s, %s, %s, %s, %s, %s)",
        (patient_id, doctor['id'], medicine_name, dosage, frequency, duration_days)
    )
    return RedirectResponse("/doctor_dashboard", status_code=303)

@router.post("/api/medication/log")
async def log_medication(request: Request, prescription_id: int = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
        
    import datetime
    now = datetime.datetime.now()
    
    # Check if already logged for today
    existing = fetch_one(
        "SELECT id FROM medication_logs WHERE prescription_id = %s AND date_taken = %s",
        (prescription_id, now.date())
    )
    if existing:
        return RedirectResponse("/patient_dashboard", status_code=303)
        
    try:
        execute_query(
            "INSERT INTO medication_logs (prescription_id, date_taken, time_taken) VALUES (%s, %s, %s)",
            (prescription_id, now.date(), now.time())
        )
    except Exception:
        pass # Probably duplicate for today
    return RedirectResponse("/patient_dashboard", status_code=303)

@router.post("/api/medication/log_doctor")
async def log_medication_doctor(request: Request, prescription_id: int = Form(...), date_taken: str = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'doctor':
        return RedirectResponse("/login")
        
    import datetime
    now = datetime.datetime.now()
    try:
        execute_query(
            "INSERT INTO medication_logs (prescription_id, date_taken, time_taken) VALUES (%s, %s, %s)",
            (prescription_id, date_taken, now.time())
        )
    except Exception:
        pass
    return RedirectResponse("/doctor_dashboard", status_code=303)

@router.post("/patient/preferences")
async def update_patient_preferences(request: Request, preferences: str = Form(...)):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return RedirectResponse("/login")
    execute_query("UPDATE patients SET preferences = %s WHERE user_id = %s", (preferences, user['id']))
    return RedirectResponse("/patient_dashboard", status_code=303)

@router.get("/cart", response_class=HTMLResponse)
async def cart_page(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse(request=request, name="cart.html", context={"request": request, "user": user})

from fastapi.responses import JSONResponse
@router.post("/patient/checkout")
async def process_checkout(request: Request):
    user = request.session.get("user")
    if not user or user['role'] != 'patient':
        return JSONResponse({"status": "error", "message": "Unauthorized"}, status_code=401)
    
    try:
        data = await request.json()
    except Exception:
        data = {}
        
    items = data.get("items", [])
    
    from app.services.email_service import send_medicine_purchase_email
    
    summary_lines = []
    total = 0
    for item in items:
        med_id = item.get("medicine_id")
        qty = item.get("quantity", 1)
        name = item.get("name", "Unknown")
        price = item.get("price", 0)
        
        line_total = qty * price
        total += line_total
        
        summary_lines.append(f"- {name} (Qty: {qty}) - ₹{line_total:.2f}")
        
        if med_id:
            execute_query("UPDATE pharmacy_stock SET quantity = quantity - %s WHERE id = %s", (qty, med_id))
            
    summary_lines.append(f"Total: ₹{total:.2f}")
    summary = "\n".join(summary_lines)
    
    try:
        send_medicine_purchase_email(user['email'], user['full_name'], summary)
    except Exception as e:
        print(f"Error sending email: {e}")
        pass
        
    return JSONResponse({"status": "success"})
