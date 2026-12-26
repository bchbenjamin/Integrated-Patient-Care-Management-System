import asyncio
from starlette.requests import Request
from app.routers import pharmacy


def _request(role="patient", user_id=1):
    return Request({"type":"http","method":"GET","path":"/pharmacy",
        "headers":[],"session":{"user":{"id":user_id,"role":role,"full_name":"Demo Patient"}}})


def test_pharmacy_shows_only_available_rows_and_no_price_fields(monkeypatch):
    queries=[]
    def fetch_one(query, params=None):
        return {"id":9}
    def fetch_all(query, params=None):
        queries.append(query)
        return [{"id":1,"medicine_name":"Paracetamol","quantity":5,"price":99}]
    monkeypatch.setattr(pharmacy,"fetch_one",fetch_one)
    monkeypatch.setattr(pharmacy,"fetch_all",fetch_all)
    async def no_image(name):
        return None
    monkeypatch.setattr("app.services.medicine_details.get_medicine_image",no_image)
    response=asyncio.run(pharmacy.pharmacy_page(_request()))
    assert response.template.name == "pharmacy.html"
    assert all("quantity>0" in q.replace(" ","") for q in queries)
    assert "price" not in response.context["otc_medicines"][0]


def test_pharmacy_rejects_non_patient():
    response=asyncio.run(pharmacy.pharmacy_page(_request("doctor")))
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
