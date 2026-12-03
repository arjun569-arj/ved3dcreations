"""Regression tests for the payment, credits and security fixes.

Runs the real routes against an in-memory MongoDB (mongomock-motor) with a fake
Razorpay client and email sender, so nothing touches real services.
"""
import asyncio
import importlib
from datetime import datetime, timezone, timedelta

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.core import security
from app.core.security import create_token, hash_password
from app.main import validation_error_handler
from app.core.middleware import RateLimitMiddleware

DB_MODULES = [
    "app.core.database", "app.core.security", "app.core.utils", "app.core.tasks",
    "app.services.payments", "app.services.notifications",
    "app.routes.auth", "app.routes.orders", "app.routes.cart", "app.routes.admin",
    "app.routes.referral", "app.routes.chat", "app.routes.core", "app.routes.products",
    "app.services.designs", "app.routes.designs",
    "app.services.coupons", "app.routes.coupons", "app.services.rag",
]


class FakeRazorpay:
    """Stands in for razorpay.Client. Signatures are valid only for 'sig:<order>|<payment>'."""

    def __init__(self):
        self.created = []
        self.refunds = []
        self.captured = {}  # rzp_order_id -> payment dict
        outer = self

        class Order:
            def create(self, data):
                rzp_id = f"order_rzp_{len(outer.created) + 1}"
                outer.created.append({"id": rzp_id, **data})
                return {"id": rzp_id, **data}

            def payments(self, rzp_order_id):
                payment = outer.captured.get(rzp_order_id)
                return {"items": [payment] if payment else []}

        class Payment:
            def refund(self, payment_id, data):
                outer.refunds.append((payment_id, data))
                return {"id": f"rfnd_{len(outer.refunds)}"}

        class Utility:
            def verify_payment_signature(self, params):
                expected = f"sig:{params['razorpay_order_id']}|{params['razorpay_payment_id']}"
                if params["razorpay_signature"] != expected:
                    raise ValueError("bad signature")

        self.order, self.payment, self.utility = Order(), Payment(), Utility()


@pytest.fixture
def env(monkeypatch, tmp_path):
    db = AsyncMongoMockClient()["test"]
    for name in DB_MODULES:
        monkeypatch.setattr(importlib.import_module(name), "db", db)

    rzp = FakeRazorpay()
    monkeypatch.setattr(importlib.import_module("app.services.payments"), "razorpay_client", rzp)

    sent = []
    monkeypatch.setattr(importlib.import_module("app.services.email"), "_send_sync",
                        lambda to, subject, html: sent.append({"to": to, "subject": subject, "html": html}))

    from app.routes import auth, orders, cart, admin, referral, chat, core, products, designs, coupons
    from app.core.config import settings as app_settings
    monkeypatch.setattr(app_settings, "DESIGN_STORAGE_DIR", str(tmp_path / "designs"))
    app = FastAPI()
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.include_router(core.router, prefix="/api")
    app.include_router(auth.router, prefix="/api/auth")
    app.include_router(products.router, prefix="/api")
    app.include_router(cart.router, prefix="/api/cart")
    app.include_router(orders.router, prefix="/api/orders")
    app.include_router(admin.router, prefix="/api/admin")
    app.include_router(chat.router, prefix="/api/chat")
    app.include_router(referral.router, prefix="/api/referral")
    app.include_router(designs.router, prefix="/api/designs")
    app.include_router(designs.admin_router, prefix="/api/admin/designs")
    app.include_router(coupons.router, prefix="/api/coupons")
    app.include_router(coupons.admin_router, prefix="/api/admin/coupons")

    run = lambda coro: asyncio.run(coro)
    run(db.products.insert_many([
        {"id": "p1", "slug": "p1", "name": "Dragon", "description": "d", "price": 1000.0, "category_id": "c1"},
        {"id": "p2", "slug": "p2", "name": "Vase", "description": "d", "price": 400.0, "category_id": "c1"},
    ]))

    class Env:
        pass
    e = Env()
    e.db, e.rzp, e.sent, e.run = db, rzp, sent, run
    e.client = TestClient(app)

    def make_user(uid, credits=0.0, is_admin=False, **extra):
        run(db.users.insert_one({
            "id": uid, "email": f"{uid}@example.com", "name": uid.title(), "is_admin": is_admin,
            "credits": credits, "password": hash_password("password1"), "referral_code": uid.upper(), **extra,
        }))
        return {"Authorization": f"Bearer {create_token(uid, f'{uid}@example.com', is_admin)}"}
    e.make_user = make_user
    e.user = lambda uid: run(db.users.find_one({"id": uid}))
    e.order = lambda oid: run(db.orders.find_one({"id": oid}))
    return e


ADDRESS = {"fullName": "Asha", "address": "1 MG Road", "city": "Mysore", "state": "KA", "pincode": "570001", "phone": "9999999999"}


def place(env, headers, items=None, method="razorpay", credits=0, **extra):
    body = {"items": items or [{"product_id": "p1", "quantity": 1}], "payment_method": method,
            "shipping_address": ADDRESS, "credits_used": credits, "total_amount": 1, **extra}
    return env.client.post("/api/orders", json=body, headers=headers)


def pay(env, headers, order_id, rzp_order_id, payment_id="pay_1", signature=None):
    return env.client.put(f"/api/orders/{order_id}/payment", headers=headers, json={
        "payment_status": "paid", "razorpay_order_id": rzp_order_id, "razorpay_payment_id": payment_id,
        "razorpay_signature": signature or f"sig:{rzp_order_id}|{payment_id}",
    })


# --- Order creation -----------------------------------------------------------

def test_server_computes_total_and_ignores_client_amount(env):
    h = env.make_user("u1")
    r = place(env, h, method="cod", total_amount=1)
    assert r.status_code == 200, r.text
    # ₹1000 outside Bangalore is under the ₹1500 free-shipping limit -> +150
    assert r.json()["total_amount"] == 1150
    assert r.json()["payment_status"] == "Cash on Delivery"


def test_rejects_unknown_payment_method(env):
    h = env.make_user("u1")
    r = place(env, h, method="upi")
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)  # readable message for the frontend toast


def test_rejects_negative_quantity_and_unknown_products(env):
    h = env.make_user("u1")
    r = place(env, h, items=[{"product_id": "p1", "quantity": 1}, {"product_id": "p2", "quantity": -1}])
    assert r.status_code == 422
    r = place(env, h, items=[{"product_id": "nope", "quantity": 1}])
    assert r.status_code == 400


def test_insufficient_credits_rejected_and_credits_capped(env):
    h = env.make_user("u1", credits=50)
    assert place(env, h, credits=100).status_code == 400
    assert env.user("u1")["credits"] == 50

    h2 = env.make_user("u2", credits=5000)
    r = place(env, h2, method="cod", credits=5000)
    assert r.json()["credits_used"] == 1150 and r.json()["total_amount"] == 0
    assert env.user("u2")["credits"] == 3850


def test_order_fully_covered_by_credits_is_paid_without_gateway(env):
    h = env.make_user("u1", credits=2000)
    r = place(env, h, method="razorpay", credits=2000)
    assert r.json()["payment_status"] == "paid"
    assert env.rzp.created == []


# --- Payment status: the credit-refund loop and forged payments ----------------

def test_failed_payment_refunds_credits_only_once(env):
    h = env.make_user("u1", credits=100)
    oid = place(env, h, credits=100).json()["id"]
    assert env.user("u1")["credits"] == 0

    fail = lambda: env.client.put(f"/api/orders/{oid}/payment", headers=h, json={"payment_status": "payment failed"})
    assert fail().status_code == 200
    assert env.user("u1")["credits"] == 100
    # The old exploit: flip back to pending and fail again for another refund.
    back = env.client.put(f"/api/orders/{oid}/payment", headers=h, json={"payment_status": "pending"})
    assert back.status_code == 422
    assert fail().status_code == 200
    assert env.user("u1")["credits"] == 100


def test_customer_cannot_mark_cod_or_unverified_order_paid(env):
    h = env.make_user("u1")
    oid = place(env, h, method="cod").json()["id"]
    r = env.client.put(f"/api/orders/{oid}/payment", headers=h, json={"payment_status": "paid"})
    assert r.status_code == 400


def test_razorpay_amount_comes_from_stored_order(env):
    h = env.make_user("u1")
    oid = place(env, h).json()["id"]
    r = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": oid, "amount": 1})
    assert r.status_code == 200
    assert env.rzp.created[0]["amount"] == 115000  # ₹1150 in paise, not the ₹1 the client sent
    assert env.order(oid)["razorpay_order_id"] == r.json()["id"]


def test_old_frontend_without_order_id_still_works(env):
    h = env.make_user("u1")
    oid = place(env, h).json()["id"]
    r = env.client.post("/api/orders/create-razorpay-order", headers=h,
                        json={"amount": 1, "items": [], "shipping_address": ADDRESS})
    assert r.status_code == 200
    assert env.order(oid)["razorpay_order_id"] == r.json()["id"]


def test_payment_for_another_razorpay_order_is_rejected(env):
    h = env.make_user("u1")
    cheap = place(env, h, items=[{"product_id": "p2", "quantity": 1}]).json()["id"]
    pricey = place(env, h, items=[{"product_id": "p1", "quantity": 3}]).json()["id"]
    cheap_rzp = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": cheap}).json()["id"]
    env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": pricey})

    # Genuine signature for the cheap payment, submitted against the expensive order.
    r = pay(env, h, pricey, cheap_rzp)
    assert r.status_code == 400
    assert env.order(pricey)["payment_status"] == "pending"


def test_valid_payment_marks_paid_once_and_cannot_be_reused(env):
    h = env.make_user("u1")
    a = place(env, h).json()["id"]
    b = place(env, h).json()["id"]
    rzp_a = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": a}).json()["id"]
    rzp_b = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": b}).json()["id"]

    assert pay(env, h, a, rzp_a, signature="forged").status_code == 400
    assert pay(env, h, a, rzp_a).status_code == 200
    assert env.order(a)["payment_status"] == "paid"
    confirmations = [m for m in env.sent if "Order Confirmation" in m["subject"]]
    assert pay(env, h, a, rzp_a).status_code == 200  # idempotent
    assert len([m for m in env.sent if "Order Confirmation" in m["subject"]]) == len(confirmations) == 1

    # Same payment id replayed onto order b
    assert pay(env, h, b, rzp_b, payment_id="pay_1", signature=f"sig:{rzp_b}|pay_1").status_code == 400


def test_late_payment_after_failure_reclaims_credits(env):
    h = env.make_user("u1", credits=100)
    oid = place(env, h, credits=100).json()["id"]
    rzp = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": oid}).json()["id"]
    env.client.put(f"/api/orders/{oid}/payment", headers=h, json={"payment_status": "payment failed"})
    assert env.user("u1")["credits"] == 100
    assert pay(env, h, oid, rzp).status_code == 200
    assert env.order(oid)["payment_status"] == "paid"
    assert env.user("u1")["credits"] == 0


# --- Cancellation refunds -------------------------------------------------------

def test_cancel_returns_credits_once(env):
    h = env.make_user("u1", credits=200)
    oid = place(env, h, method="cod", credits=200).json()["id"]
    assert env.client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 200
    assert env.user("u1")["credits"] == 200
    assert env.client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 400
    assert env.user("u1")["credits"] == 200


def test_failed_then_cancelled_order_refunds_credits_once(env):
    h = env.make_user("u1", credits=100)
    oid = place(env, h, credits=100).json()["id"]
    env.client.put(f"/api/orders/{oid}/payment", headers=h, json={"payment_status": "payment failed"})
    assert env.client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 200
    assert env.user("u1")["credits"] == 100


def test_cancelling_paid_order_refunds_through_razorpay(env):
    h = env.make_user("u1")
    oid = place(env, h).json()["id"]
    rzp = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": oid}).json()["id"]
    pay(env, h, oid, rzp)
    r = env.client.post(f"/api/orders/{oid}/cancel", headers=h)
    assert r.json()["refund_status"] == "refunded"
    assert env.rzp.refunds == [("pay_1", {"amount": 115000})]
    assert env.order(oid)["payment_status"] == "refunded"


def test_admin_cancel_also_refunds(env):
    h = env.make_user("u1", credits=300)
    ah = env.make_user("boss", is_admin=True)
    oid = place(env, h, method="cod", credits=300).json()["id"]
    r = env.client.put(f"/api/admin/orders/{oid}/status", headers=ah, json={"order_status": "cancelled"})
    assert r.status_code == 200
    assert env.user("u1")["credits"] == 300
    env.client.put(f"/api/admin/orders/{oid}/status", headers=ah, json={"order_status": "cancelled"})
    assert env.user("u1")["credits"] == 300


# --- Referral rewards and encashment -------------------------------------------

def test_referral_reward_paid_once_and_reversed_on_cancel(env):
    env.make_user("ref")
    h = env.make_user("buyer", referred_by="ref")
    ah = env.make_user("boss", is_admin=True)
    oid = place(env, h, method="cod").json()["id"]
    for _ in range(2):
        env.client.put(f"/api/admin/orders/{oid}/status", headers=ah, json={"order_status": "delivered"})
    assert env.user("ref")["credits"] == pytest.approx(57.5)  # 5% of 1150, once
    env.client.put(f"/api/admin/orders/{oid}/status", headers=ah, json={"order_status": "cancelled"})
    assert env.user("ref")["credits"] == 0


def test_encashment_takes_balance_once(env):
    h = env.make_user("u1", credits=1500)
    assert env.client.post("/api/referral/encash", headers=h).status_code == 200
    assert env.user("u1")["credits"] == 0
    assert env.client.post("/api/referral/encash", headers=h).status_code == 400
    req = env.run(env.db.encashment_requests.find_one({"user_id": "u1"}))
    assert req["amount"] == 1500

    h_low = env.make_user("u2", credits=999)
    assert env.client.post("/api/referral/encash", headers=h_low).status_code == 400
    assert env.user("u2")["credits"] == 999


def test_encashment_rejection_refunds_once(env):
    h = env.make_user("u1", credits=1200)
    ah = env.make_user("boss", is_admin=True)
    env.client.post("/api/referral/encash", headers=h)
    rid = env.run(env.db.encashment_requests.find_one({"user_id": "u1"}))["id"]
    assert env.client.put(f"/api/admin/encashment-requests/{rid}", headers=ah, json={"status": "rejected"}).status_code == 200
    assert env.client.put(f"/api/admin/encashment-requests/{rid}", headers=ah, json={"status": "rejected"}).status_code == 400
    assert env.user("u1")["credits"] == 1200


def test_referral_invites_are_rate_limited_per_day(env):
    h = env.make_user("u1")
    for i in range(20):
        assert env.client.post("/api/referral/send", headers=h, json={"email": f"f{i}@example.com"}).status_code == 200
    assert env.client.post("/api/referral/send", headers=h, json={"email": "f99@example.com"}).status_code == 429


# --- Background reconciliation --------------------------------------------------

def test_stale_order_is_marked_paid_if_razorpay_captured_it(env):
    from app.core.tasks import process_stale_payment
    h = env.make_user("u1", credits=100)
    paid_id = place(env, h, credits=50).json()["id"]
    lost_id = place(env, h, credits=50).json()["id"]
    rzp = env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": paid_id}).json()["id"]
    env.rzp.captured[rzp] = {"id": "pay_late", "status": "captured"}

    env.run(process_stale_payment(env.order(paid_id)))
    env.run(process_stale_payment(env.order(lost_id)))
    assert env.order(paid_id)["payment_status"] == "paid"
    assert env.order(lost_id)["payment_status"] == "payment failed"
    assert env.user("u1")["credits"] == 50  # only the abandoned order's credits came back


# --- Auth and privacy -------------------------------------------------------------

def test_profile_does_not_leak_password_hash(env):
    h = env.make_user("u1")
    body = env.client.get("/api/auth/me", headers=h).json()
    assert "password" not in body


def test_forgot_password_is_case_insensitive(env):
    env.make_user("u1")
    env.client.post("/api/auth/forgot-password", json={"email": "U1@Example.COM"})
    assert env.run(env.db.password_reset_tokens.count_documents({})) == 1


def test_password_reset_logs_out_old_sessions(env):
    h = env.make_user("u1")
    env.run(env.db.password_reset_tokens.insert_one({
        "token": "tok", "user_id": "u1", "used": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }))
    # Make the existing token clearly older than the reset.
    old = {"Authorization": "Bearer " + security.jwt.encode(
        {"user_id": "u1", "iat": int(datetime.now(timezone.utc).timestamp()) - 60,
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        security.settings.JWT_SECRET, algorithm="HS256")}
    assert env.client.get("/api/auth/me", headers=old).status_code == 200
    assert env.client.post("/api/auth/reset-password", json={"token": "tok", "password": "newpass123"}).status_code == 200
    assert env.client.get("/api/auth/me", headers=old).status_code == 401
    assert env.client.post("/api/auth/reset-password", json={"token": "tok", "password": "newpass123"}).status_code == 400


def test_chat_transcripts_require_owner_or_admin(env):
    owner = env.make_user("u1")
    other = env.make_user("u2")
    admin = env.make_user("boss", is_admin=True)
    env.run(env.db.chat_sessions.insert_one({"id": "s1", "user_id": "u1", "messages": [], "status": "open",
                                             "is_active": True, "created_at": datetime.now(timezone.utc),
                                             "updated_at": datetime.now(timezone.utc)}))
    assert env.client.get("/api/chat/sessions/s1").status_code in (401, 403)
    assert env.client.get("/api/chat/sessions/s1", headers=other).status_code == 404
    assert env.client.get("/api/chat/sessions/s1", headers=owner).status_code == 200
    assert env.client.get("/api/chat/sessions/s1", headers=admin).status_code == 200


def test_emails_escape_user_supplied_html(env):
    r = env.client.post("/api/auth/register", json={
        "email": "victim@example.com", "password": "password1",
        "name": '<a href="https://evil.example">Claim prize</a>'})
    assert r.status_code == 200
    welcome = next(m for m in env.sent if m["to"] == "victim@example.com")
    assert '<a href="https://evil.example">' not in welcome["html"]
    assert "&lt;a href=" in welcome["html"]


# --- Misc fixes ------------------------------------------------------------------

def test_cart_rejects_bad_quantities_and_unknown_products(env):
    h = env.make_user("u1")
    assert env.client.post("/api/cart/add", headers=h, json={"product_id": "p1", "quantity": -3}).status_code == 422
    assert env.client.post("/api/cart/add", headers=h, json={"product_id": "zzz", "quantity": 1}).status_code == 404
    assert env.client.post("/api/cart/add", headers=h, json={"product_id": "p1", "quantity": 2}).status_code == 200
    assert env.client.put("/api/cart/update", headers=h, json={"product_id": "p1", "quantity": 0}).status_code == 200
    assert env.client.get("/api/cart", headers=h).json()["items"] == []


def test_product_ratings_and_sitemap(env):
    env.run(env.db.reviews.insert_many([{"product_id": "p1", "rating": 5}, {"product_id": "p1", "rating": 3}]))
    products = {p["id"]: p for p in env.client.get("/api/products").json()}
    assert products["p1"]["average_rating"] == 4 and products["p1"]["review_count"] == 2
    assert products["p2"]["review_count"] == 0
    xml = env.client.get("/api/sitemap.xml")
    assert xml.headers["content-type"].startswith("application/xml")
    assert "/products/p1</loc>" in xml.text


def test_rate_limit_uses_proxy_client_ip():
    app = FastAPI()

    @app.post("/api/auth/login")
    async def login():
        return {"ok": True}

    app.add_middleware(RateLimitMiddleware, limits={"/api/auth/login": (2, 60)})
    c = TestClient(app)
    alice = {"X-Forwarded-For": "6.6.6.6, 1.1.1.1"}  # first entry is forgeable, last is the proxy's
    bob = {"X-Forwarded-For": "2.2.2.2"}
    assert c.post("/api/auth/login", headers=alice).status_code == 200
    assert c.post("/api/auth/login", headers={"X-Forwarded-For": "7.7.7.7, 1.1.1.1"}).status_code == 200
    assert c.post("/api/auth/login", headers=alice).status_code == 429  # same real IP despite spoofed prefix
    assert c.post("/api/auth/login", headers=bob).status_code == 200    # other users unaffected


# --- Shared login cookie for other *.ved3dcreations.com sites --------------------

def test_login_sets_shared_session_cookie(env):
    env.make_user("u1")
    r = env.client.post("/api/auth/login", json={"email": "u1@example.com", "password": "password1"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("ved3d_session=")
    for attr in ("Domain=.ved3dcreations.com", "HttpOnly", "Secure", "SameSite=lax", "Max-Age=86400"):
        assert attr.lower() in cookie.lower(), attr
    # The cookie holds a token the API itself accepts.
    token = cookie.split(";")[0].split("=", 1)[1]
    assert env.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_register_sets_cookie_session_refresh_and_logout(env):
    r = env.client.post("/api/auth/register", json={"email": "new@example.com", "password": "password1", "name": "New"})
    assert "ved3d_session=" in r.headers["set-cookie"]

    h = env.make_user("u1")
    assert env.client.post("/api/auth/session").status_code in (401, 403)  # needs a login
    r = env.client.post("/api/auth/session", headers=h)
    assert r.status_code == 200 and "ved3d_session=" in r.headers["set-cookie"]

    r = env.client.post("/api/auth/logout")
    assert r.status_code == 200
    cleared = r.headers["set-cookie"].lower()
    assert cleared.startswith('ved3d_session=""') or "max-age=0" in cleared
