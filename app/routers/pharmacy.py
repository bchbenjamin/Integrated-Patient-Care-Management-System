"""Patient-facing, availability-only medicine catalogue."""

import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from app.core.db import fetch_all, fetch_one

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("/pharmacy")
async def pharmacy_page(request: Request):
    user = request.session.get("user")
    if not user or user["role"] != "patient":
        return RedirectResponse("/login", status_code=303)
    patient = fetch_one("SELECT id FROM patients WHERE user_id=%s", (user["id"],))
    otc = fetch_all("""SELECT id,medicine_name,generic_name,description,dosage_form,strength,
        quantity,image_url FROM pharmacy_stock
        WHERE category='otc' AND quantity>0 ORDER BY medicine_name""")
    prescribed = []
    if patient:
        prescribed = fetch_all(
            """SELECT DISTINCT ps.id,ps.medicine_name,ps.generic_name,
            ps.description,ps.dosage_form,ps.strength,ps.quantity,ps.image_url,
            p.dosage AS prescribed_dosage,p.frequency AS prescribed_frequency,
            p.duration_days,u.full_name AS doctor_name
            FROM pharmacy_stock ps JOIN prescriptions p
            ON LOWER(ps.medicine_name)=LOWER(p.medicine_name)
            JOIN doctors d ON p.doctor_id=d.id JOIN users u ON d.user_id=u.id
            WHERE p.patient_id=%s AND ps.quantity>0
            AND (p.start_date IS NULL OR p.start_date<=CURRENT_DATE)
            AND (p.end_date IS NULL OR p.end_date>=CURRENT_DATE)
            ORDER BY ps.medicine_name""",
            (patient["id"],),
        )
    from app.services.medicine_details import get_medicine_image

    async def images(rows):
        results = await asyncio.gather(
            *(get_medicine_image(m["medicine_name"]) for m in rows), return_exceptions=True
        )
        for med, result in zip(rows, results):
            med["image_url"] = (
                result
                if isinstance(result, str) and result.startswith("https://")
                else med.get("image_url") or "https://placehold.co/400x300/e1f4df/0f3e17?text=Medicine"
            )

    await images(otc)
    await images(prescribed)
    for medicine in [*otc, *prescribed]:
        medicine.pop("price", None)
    return templates.TemplateResponse(
        request=request,
        name="pharmacy.html",
        context={"request": request, "user": user, "otc_medicines": otc, "prescribed_medicines": prescribed},
    )
