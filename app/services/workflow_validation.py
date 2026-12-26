"""Pure validation helpers for appointment and prescription drafts."""

from datetime import date, datetime, time
import os
import re
from zoneinfo import ZoneInfo

_TIME = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_DATE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")


def parse_future_appointment_slot(date_value: str, time_value: str, now: datetime | None = None):
    if not _DATE.fullmatch(str(date_value)) or not _TIME.fullmatch(str(time_value)):
        raise ValueError("Use a future date in YYYY-MM-DD format and time in 24-hour HH:MM format.")
    try:
        appointment_date = date.fromisoformat(date_value)
        appointment_time = time.fromisoformat(time_value)
    except ValueError as exc:
        raise ValueError("The appointment date or time is invalid.") from exc
    timezone = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
    current = now or datetime.now(timezone)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone)
    slot = datetime.combine(appointment_date, appointment_time, tzinfo=timezone)
    if slot <= current:
        raise ValueError("Appointment date and time must be in the future.")
    return appointment_date, appointment_time


def validate_appointment_source(query: str, doctor_name: str, date_value: str, time_value: str):
    """Require every appointment detail proposed by an LLM to appear in the user's message."""
    source = str(query or "")
    normalized_source = re.sub(r"[^a-z0-9]", "", source.lower())
    normalized_doctor = re.sub(r"[^a-z0-9]", "", str(doctor_name or "").lower())
    if not normalized_doctor or normalized_doctor not in normalized_source:
        raise ValueError("Please name the doctor by their full name. I won't choose one for you.")
    dates = re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", source)
    if len(set(dates)) != 1 or str(date_value) not in dates:
        raise ValueError(
            "Please provide one explicit appointment date in YYYY-MM-DD format. I won't infer it."
        )
    if re.search(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\s*(?:am|pm)\b", source, re.IGNORECASE):
        raise ValueError("Please use 24-hour HH:MM time format. I won't guess AM/PM.")
    times = re.findall(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b", source)
    canonical_times = {value.zfill(5) for value in times}
    proposed_time = str(time_value).zfill(5)
    if len(canonical_times) != 1 or proposed_time not in canonical_times:
        raise ValueError(
            "Please provide one explicit appointment time in 24-hour HH:MM format. I won't infer it."
        )
    return True


def validate_prescription_fields(
    medicine_name: str,
    dosage: str,
    frequency: str,
    duration_days: int,
    schedule_type: str,
    dose_times: str = "",
    interval_hours: int | None = None,
    notes: str = "",
):
    if not medicine_name.strip() or len(medicine_name.strip()) > 120:
        raise ValueError("An exact medicine name (up to 120 characters) is required.")
    if not dosage.strip() or len(dosage.strip()) > 80:
        raise ValueError("An exact dosage (up to 80 characters) is required.")
    if not frequency.strip() or len(frequency.strip()) > 120:
        raise ValueError("An exact frequency (up to 120 characters) is required.")
    if not 1 <= int(duration_days) <= 365:
        raise ValueError("Duration must be between 1 and 365 days.")
    if len(notes) > 500:
        raise ValueError("Notes must be 500 characters or fewer.")
    if schedule_type == "fixed_times":
        times = [value.strip() for value in dose_times.split(",") if value.strip()]
        if not times or len(times) > 8 or any(not _TIME.fullmatch(value) for value in times):
            raise ValueError("Provide one to eight explicit administration times in HH:MM format.")
        if len(set(times)) != len(times):
            raise ValueError("Administration times must not contain duplicates.")
        return times, None
    if schedule_type == "interval":
        if interval_hours is None or not 1 <= int(interval_hours) <= 24:
            raise ValueError("Provide an interval between 1 and 24 hours.")
        return None, int(interval_hours)
    raise ValueError("Unsupported schedule type.")
