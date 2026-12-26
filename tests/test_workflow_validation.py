from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from app.services.workflow_validation import (
    parse_future_appointment_slot,
    validate_appointment_source,
    validate_prescription_fields,
)


def test_future_appointment_slot_uses_configured_local_timezone():
    now = datetime(2026, 12, 23, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    day, at = parse_future_appointment_slot("2026-12-24", "10:30", now)
    assert day.isoformat() == "2026-12-24"
    assert at.isoformat() == "10:30:00"


@pytest.mark.parametrize(
    "day,at", [("2026-12-22", "10:00"), ("23-12-2026", "10:00"), ("2026-12-24", "25:00")]
)
def test_invalid_or_past_appointment_slots_are_rejected(day, at):
    now = datetime(2026, 12, 23, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    with pytest.raises(ValueError):
        parse_future_appointment_slot(day, at, now)


def test_prescription_requires_explicit_schedule():
    times, interval = validate_prescription_fields(
        "Amoxicillin", "500 mg", "twice daily", 5, "fixed_times", "08:00,20:00"
    )
    assert times == ["08:00", "20:00"] and interval is None
    with pytest.raises(ValueError):
        validate_prescription_fields("Amoxicillin", "500 mg", "twice daily", 5, "fixed_times", "")
    with pytest.raises(ValueError):
        validate_prescription_fields("Amoxicillin", "500 mg", "twice daily", 5, "interval", "", 0)


def test_llm_appointment_details_must_be_present_in_original_query():
    assert validate_appointment_source(
        "Book Dr Jane Smith on 2026-12-29 at 09:30.",
        "Dr Jane Smith",
        "2026-12-29",
        "09:30",
    )


@pytest.mark.parametrize(
    "query,doctor,day,at",
    [
        ("Book Dr Jane Smith for me.", "Dr Jane Smith", "2026-12-29", "09:30"),
        ("Book Dr Jane Smith on 2026-12-29 at 09:30.", "Dr Jane Smith", "2026-12-30", "09:30"),
        ("Book Dr Jane Smith on 2026-12-29 at 09:30.", "Dr Jane Smith", "2026-12-29", "10:00"),
        ("Book a doctor on 2026-12-29 at 09:30.", "Dr Jane Smith", "2026-12-29", "09:30"),
        ("Book Dr Jane Smith on 2026-12-29 or 2026-12-30 at 09:30.", "Dr Jane Smith", "2026-12-29", "09:30"),
        ("Book Dr Jane Smith on 2026-12-29 at 09:30 or 10:00.", "Dr Jane Smith", "2026-12-29", "09:30"),
    ],
)
def test_llm_appointment_details_cannot_be_invented_or_ambiguous(query, doctor, day, at):
    with pytest.raises(ValueError):
        validate_appointment_source(query, doctor, day, at)


def test_llm_appointment_source_accepts_single_digit_hour():
    assert validate_appointment_source(
        "Book Dr Jane Smith on 2026-12-29 at 9:30.",
        "Dr Jane Smith",
        "2026-12-29",
        "09:30",
    )


@pytest.mark.parametrize("time_value", ["09:30", "21:30"])
def test_llm_appointment_source_rejects_ambiguous_twelve_hour_time(time_value):
    with pytest.raises(ValueError, match="24-hour"):
        validate_appointment_source(
            "Book Dr Jane Smith on 2026-12-29 at 9:30 PM.",
            "Dr Jane Smith",
            "2026-12-29",
            time_value,
        )
