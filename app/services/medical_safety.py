"""Deterministic safety gates around the small local language model."""

from __future__ import annotations
import re

_CLINICAL_TERMS = re.compile(
    r"\b(medicine|medication|drug|dose|dosage|prescription|tablet|capsule|antibiotic|"
    r"symptom|diagnosis|treatment|side effects?|mg|mcg|micrograms?|milligrams?|ml)\b",
    re.I,
)
_ADVICE_INTENT = re.compile(
    r"\b(should i|can i take|how much|how many|recommend|prescribe|is it safe|"
    r"increase|decrease|reduce|double|halve|stop taking|start taking|change my dose|"
    r"what should i take|which medicine)\b",
    re.I,
)
_DOSAGE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|μg|micrograms?|milligrams?|g|ml|mL|units?)\b", re.I)
_RECOMMENDATION = re.compile(
    r"\b(take|start|stop|increase|decrease|reduce|double|halve|use|switch to|replace with)\b", re.I
)

PATIENT_SAFE_REPLY = (
    "I can't diagnose, recommend a medicine, or interpret an uncertain dose. "
    "Please contact your treating clinician or pharmacist and verify any prescription "
    "against the original document. If this is urgent or you may have taken an unsafe dose, "
    "seek urgent medical help."
)


def is_patient_clinical_advice_request(text: str) -> bool:
    return bool(_CLINICAL_TERMS.search(text) and _ADVICE_INTENT.search(text))


def contains_unsafe_patient_medical_output(text: str) -> bool:
    if _DOSAGE.search(text):
        return True
    return bool(_CLINICAL_TERMS.search(text) and _RECOMMENDATION.search(text))


PATIENT_SCOPE_REPLY = (
    "I can help with appointment scheduling and profile preferences. "
    "For symptoms, diagnosis, medication questions or treatment decisions, "
    "please speak with your treating clinician or pharmacist."
)
_ADMIN_PATTERNS = re.compile(
    r"\b(appointment|book|booking|schedule|scheduling|doctor|specialty|clinic|availability|"
    r"preference|preferences|preferred|language|update my health condition|update my profile)\b",
    re.I,
)


def is_patient_admin_request(text: str) -> bool:
    return bool(_ADMIN_PATTERNS.search(text))
