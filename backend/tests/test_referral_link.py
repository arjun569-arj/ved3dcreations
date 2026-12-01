from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes import referral as referral_route


class FakeCollection:
    def __init__(self, find_one_results=None):
        self.find_one_results = list(find_one_results or [])
        self.inserted = []
        self.updated = []

    async def find_one(self, query, projection=None):
        if self.find_one_results:
            return self.find_one_results.pop(0)
        return None

    async def insert_one(self, doc):
        self.inserted.append(doc)
        return {"inserted_id": "fake-id"}

    async def count_documents(self, query):
        return 0

    async def update_one(self, query, update):
        self.updated.append((query, update))
        return {"matched_count": 1}


class FakeDB:
    def __init__(self):
        self.settings = FakeCollection(find_one_results=[{"referral_enabled": True}])
        self.users = FakeCollection(find_one_results=[None])
        self.referrals = FakeCollection(find_one_results=[None])


def test_send_referral_email_uses_login_route(monkeypatch):
    fake_db = FakeDB()
    monkeypatch.setattr(referral_route, "db", fake_db)
    monkeypatch.setenv("FRONTEND_URL", "https://ved3dcreations.com")

    sent_emails = []

    def fake_send_email(to_email, subject, html):
        sent_emails.append(
            {
                "to_email": to_email,
                "subject": subject,
                "html": html,
            }
        )

    monkeypatch.setattr(referral_route, "send_email", fake_send_email)

    app = FastAPI()
    app.include_router(referral_route.router, prefix="/referral")
    app.dependency_overrides[referral_route.get_current_user] = lambda: {
        "id": "user-1",
        "name": "Arjun",
        "email": "arjun@example.com",
        "referral_code": "ABCD1234",
    }

    client = TestClient(app)
    response = client.post("/referral/send", json={"email": "friend@example.com"})

    assert response.status_code == 200
    assert response.json()["message"] == "Referral sent successfully"
    assert len(sent_emails) == 1
    assert "https://ved3dcreations.com/login?ref=ABCD1234" in sent_emails[0]["html"]
    assert "/auth?ref=" not in sent_emails[0]["html"]

