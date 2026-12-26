from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.core.auth import login_user, register_patient
import os
from urllib.parse import urlencode
from app.core.oauth_state import issue_oauth_state

import pyotp
import qrcode
import qrcode.image.svg
import io
from app.core.db import execute_query

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.session.get("user"):
        return RedirectResponse("/")
    return templates.TemplateResponse(request=request, name="login.html", context={"request": request})


@router.post("/login")
async def login(request: Request, email: str = Form(...), password: str = Form(...)):
    form_data = await request.form()

    # Check if recaptcha is required
    failed_logins = request.session.get("failed_logins", 0)
    if failed_logins >= 3:
        recaptcha = form_data.get("ease_captcha")
        if not recaptcha:
            return templates.TemplateResponse(
                request=request,
                name="login.html",
                context={
                    "request": request,
                    "error": "Please complete the reCAPTCHA.",
                    "require_captcha": True,
                },
            )

    user = login_user(email, password)
    if user:
        request.session["failed_logins"] = 0
        for k, v in user.items():
            if hasattr(v, "isoformat"):
                user[k] = v.isoformat()

        # Check if TOTP is enabled
        from app.core.db import fetch_one

        db_user = fetch_one("SELECT totp_enabled FROM users WHERE id = %s", (user["id"],))
        if db_user and db_user.get("totp_enabled"):
            request.session["pending_totp_user"] = user
            return RedirectResponse("/totp", status_code=303)

        request.session["user"] = user
        return RedirectResponse("/", status_code=303)

    request.session["failed_logins"] = failed_logins + 1
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "request": request,
            "error": "Invalid email or password",
            "require_captcha": (request.session["failed_logins"] >= 3),
        },
    )


@router.get("/totp", response_class=HTMLResponse)
async def totp_page(request: Request):
    user = request.session.get("pending_totp_user")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse(
        request=request, name="totp.html", context={"request": request, "email": user["email"]}
    )


@router.post("/totp/verify")
async def verify_totp(request: Request, code: str = Form(...)):
    user = request.session.get("pending_totp_user")
    if not user:
        return RedirectResponse("/login")

    from app.core.db import fetch_one

    db_user = fetch_one("SELECT totp_secret FROM users WHERE id = %s", (user["id"],))
    if not db_user or not db_user.get("totp_secret"):
        return RedirectResponse("/login")

    totp = pyotp.TOTP(db_user["totp_secret"])
    if totp.verify(code):
        request.session.pop("pending_totp_user", None)
        request.session["user"] = user
        return RedirectResponse("/", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="totp.html",
        context={"request": request, "email": user["email"], "error": "Invalid authenticator code."},
    )


@router.get("/settings/totp", response_class=HTMLResponse)
async def settings_totp(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")

    from app.core.db import fetch_one

    db_user = fetch_one("SELECT totp_secret, totp_enabled FROM users WHERE id = %s", (user["id"],))
    if not db_user:
        return RedirectResponse("/login", status_code=303)

    secret = db_user.get("totp_secret")
    if not secret:
        secret = pyotp.random_base32()
        execute_query("UPDATE users SET totp_secret = %s WHERE id = %s", (secret, user["id"]))

    totp_uri = pyotp.totp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name="Ease Health")

    img = qrcode.make(totp_uri, image_factory=qrcode.image.svg.SvgImage)
    stream = io.BytesIO()
    img.save(stream)
    svg_data = stream.getvalue().decode("utf-8")

    return templates.TemplateResponse(
        request=request,
        name="settings_totp.html",
        context={
            "request": request,
            "svg_data": svg_data,
            "secret": secret,
            "enabled": db_user.get("totp_enabled") if db_user else False,
        },
    )


@router.post("/settings/totp/enable")
async def enable_totp(request: Request, code: str = Form(...)):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")

    from app.core.db import fetch_one

    db_user = fetch_one("SELECT totp_secret FROM users WHERE id = %s", (user["id"],))
    if not db_user or not db_user.get("totp_secret"):
        return RedirectResponse("/settings/totp?error=setup_required", status_code=303)
    totp = pyotp.TOTP(db_user["totp_secret"])

    if totp.verify(code):
        execute_query("UPDATE users SET totp_enabled = TRUE WHERE id = %s", (user["id"],))
        return RedirectResponse("/settings/totp?success=1", status_code=303)

    return RedirectResponse("/settings/totp?error=1", status_code=303)


@router.post("/settings/totp/disable")
async def disable_totp(request: Request, code: str = Form(...)):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login")
    from app.core.db import fetch_one

    db_user = fetch_one("SELECT totp_secret, totp_enabled FROM users WHERE id = %s", (user["id"],))
    if not db_user or not db_user.get("totp_enabled") or not db_user.get("totp_secret"):
        return RedirectResponse("/settings/totp?error=setup_required", status_code=303)
    if not pyotp.TOTP(db_user["totp_secret"]).verify(code):
        return RedirectResponse("/settings/totp?error=invalid_code", status_code=303)
    execute_query("UPDATE users SET totp_enabled = FALSE, totp_secret = NULL WHERE id = %s", (user["id"],))
    return RedirectResponse("/settings/totp?disabled=1", status_code=303)


@router.post("/register")
async def register(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    phone: str = Form(None),
    gender: str = Form("Other"),
    blood_group: str = Form("O+"),
    date_of_birth: str = Form(None),
    emergency_contact: str = Form(None),
):
    success, msg = register_patient(
        email, password, full_name, phone, date_of_birth, gender, blood_group, emergency_contact
    )
    if success:
        user = login_user(email, password)
        if user:
            for k, v in user.items():
                if hasattr(v, "isoformat"):
                    user[k] = v.isoformat()
            request.session["user"] = user
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request=request, name="login.html", context={"request": request, "reg_error": msg}
    )


@router.get("/auth/google/patient-login")
async def google_patient_login(request: Request):
    """Initiate Google OAuth2 login for patients.
    Combines profile, calendar, and health scopes so patients
    auto-connect their integrations on first login."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    if not client_id:
        return RedirectResponse("/login")

    # Combine all scopes: profile + calendar + health
    scopes = [
        "openid",
        "email",
        "profile",
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/calendar.events",
        "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly",
        "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly",
        "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    ]

    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback")
    state = issue_oauth_state(request.session, "google_patient_login_state")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}")


@router.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/")
