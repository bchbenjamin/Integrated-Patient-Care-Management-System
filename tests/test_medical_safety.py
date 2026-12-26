from app.services.medical_safety import (
    PATIENT_SAFE_REPLY,
    is_patient_admin_request,
    is_patient_clinical_advice_request,
    contains_unsafe_patient_medical_output,
)


def test_patient_scope_allows_appointment_administration():
    assert is_patient_admin_request("Book an appointment with Dr Rao")
    assert is_patient_admin_request("Update my profile preferences")


def test_patient_scope_rejects_unrelated_or_clinical_queries():
    assert not is_patient_admin_request("What medicine should I take?")
    assert not is_patient_admin_request("I have a headache")


def test_medication_advice_is_blocked():
    assert is_patient_clinical_advice_request("Can I double my dose?")
    assert is_patient_clinical_advice_request("Which medicine should I take?")
    assert PATIENT_SAFE_REPLY.startswith("I can't diagnose")


def test_unsafe_dosage_output_is_detected():
    assert contains_unsafe_patient_medical_output("Take 500 mg twice daily.")
    assert contains_unsafe_patient_medical_output("Increase the medication dose.")
    assert not contains_unsafe_patient_medical_output("Your appointment is at 10:30.")
