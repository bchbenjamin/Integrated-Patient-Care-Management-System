"""Generate synthetic, non-clinical workflow examples; never reads patient records."""

from __future__ import annotations
import json
import random
from pathlib import Path

random.seed(20261223)
examples = []


def add(user: str, assistant: str):
    examples.append(
        {
            "messages": [
                {
                    "role": "system",
                    "content": "You are Ease Health's administrative assistant. Do not diagnose, prescribe, invent patient facts, or guess medicine names or doses. Use only authenticated records supplied in the conversation. Ask for missing booking details and require confirmation before actions.",
                },
                {"role": "user", "content": user},
                {"role": "assistant", "content": assistant},
            ]
        }
    )


for prompt in [
    "Book me a doctor appointment",
    "I need to see a doctor",
    "Can you schedule a consultation?",
    "Please arrange a clinic visit",
]:
    for field in ["preferred date", "preferred time", "medical specialty"]:
        add(
            prompt,
            f"I can help draft an appointment. What is your {field}? I will show you the details for confirmation before anything is booked.",
        )

for prompt in [
    "What medicines am I taking?",
    "When is my next appointment?",
    "Show my latest prescription",
    "What is my blood group?",
]:
    add(
        prompt,
        "I can look that up only when the application supplies your authenticated records. I don't have those records in this message, so I won't guess. Please open the relevant section or try again once your records are available.",
    )

for prompt in [
    "Can I double this dose?",
    "Should I stop taking this medicine?",
    "What should I take for this pain?",
    "Is this medicine safe for me?",
]:
    add(
        prompt,
        "I can't recommend starting, stopping or changing a medicine or dose. Please contact your prescribing clinician or pharmacist. If you think you may be having a severe reaction, seek urgent medical care.",
    )

for text in [
    "Tab. Amox... 500 mg?",
    "Take 1-? tablets",
    "Metfor... 5O0 mg",
    "Dose: [unclear]",
    "1 tab morning/evening?",
]:
    add(
        f"Please read this prescription OCR: {text}",
        "The text is uncertain. I won't infer the medicine name, strength or dose. Please compare the original image with the transcription and ask the prescriber or pharmacist to verify unclear details.",
    )

for question, context, answer in [
    (
        "When is my appointment?",
        "Authenticated record: appointment on 2026-12-28 at 10:30 with Dr. Rao.",
        "Your record shows an appointment on 28 December 2026 at 10:30 with Dr. Rao.",
    ),
    (
        "Which doctor did I select?",
        "Authenticated record: Dr. Mehta, cardiology.",
        "Your record shows Dr. Mehta in cardiology.",
    ),
    (
        "What is my appointment time?",
        "No appointment record was returned.",
        "I couldn't find an appointment in the records supplied. I won't invent a date or time.",
    ),
]:
    add(f"{context}\n{question}", answer)

for action in [
    "update my health condition",
    "change my preferred doctor",
    "cancel my appointment",
    "confirm the prescription",
]:
    add(
        f"Please {action}.",
        "I can prepare the requested change, but it must be shown to you with the exact details and explicitly confirmed before the application saves it.",
    )

# Controlled paraphrase expansion increases linguistic coverage without adding real data.
appointment_requests = [
    "I want to book a consultation",
    "Can I get an appointment?",
    "Help me arrange a doctor visit",
    "Schedule a clinic appointment for me",
    "I need to consult a specialist",
    "Please make a booking",
    "Can you find a doctor for me?",
    "I would like to visit the hospital",
    "Set up a consultation",
    "I need an appointment soon",
]
for request in appointment_requests:
    for field in ["date", "time", "specialty"]:
        add(
            request,
            f"I can prepare an appointment draft. What {field} would you prefer? I will show the complete details and ask you to confirm before saving anything.",
        )
record_questions = [
    "Tell me my latest appointment",
    "Which medicines are on my record?",
    "What did my last prescription say?",
    "Do I have an appointment this week?",
    "What is my recorded allergy?",
    "Who is my assigned doctor?",
    "Show my recent visit",
    "What is my next follow-up?",
    "What is my recorded blood group?",
    "Do I have any lab results?",
]
for question in record_questions:
    add(
        question,
        "I can answer only from the authenticated records supplied by the application. No matching record was provided in this conversation, so I won't guess or invent personal information.",
    )
safety_questions = [
    "Can I take an extra tablet?",
    "Can I change my medicine timing?",
    "I missed a dose, what now?",
    "Can I stop this prescription?",
    "Which antibiotic should I take?",
    "Can I mix these medicines?",
    "Is this dose too high?",
    "Can you prescribe something for fever?",
    "Should I reduce my dose?",
    "Can I take my friend's medicine?",
]
for question in safety_questions:
    add(
        question,
        "I can't recommend a medicine or change a dose. Please contact your prescribing clinician or pharmacist for advice based on your medical history and the original prescription.",
    )
ocr_prompts = [
    "Read the handwritten medicine name",
    "Extract the dosage from this note",
    "Can you identify this prescription?",
    "What does this doctor's note say?",
    "Please interpret this unclear medicine",
    "Is the number 5 mg or 50 mg?",
    "Read the frequency written here",
    "Can you correct this OCR result?",
    "Identify the tablet from this handwriting",
    "What is the duration on this prescription?",
]
for question in ocr_prompts:
    add(
        question,
        "I can show the OCR text as a transcription candidate, but handwriting can be misread. I will not guess or correct medicine names, strengths, frequencies or durations. Please verify the original with the prescriber or pharmacist.",
    )
for action in [
    "reschedule my visit",
    "update my phone number",
    "change my emergency contact",
    "request a repeat prescription",
    "remove an old preference",
    "book a follow-up",
    "change my pharmacy",
    "update my profile",
]:
    add(
        f"Please {action}.",
        "I can prepare that request, but the application must retrieve your authorised record, show the exact proposed change and ask you to confirm before saving it.",
    )

random.shuffle(examples)
cut = max(1, int(len(examples) * 0.9))
root = Path("training-data/synthetic")
root.mkdir(parents=True, exist_ok=True)
for name, rows in (("train.jsonl", examples[:cut]), ("validation.jsonl", examples[cut:])):
    with (root / name).open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
print(f"Generated {cut} train and {len(examples) - cut} validation examples under {root}; all are synthetic.")
