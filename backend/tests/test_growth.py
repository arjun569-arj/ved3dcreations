"""Merchant feed, review-request and abandoned-cart emails."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

from app.core import tasks
from tests.test_payments_and_security import env, place  # noqa: F401

G = "{http://base.google.com/ns/1.0}"


def test_merchant_feed_lists_products_with_required_fields(env):
    env.run(env.db.products.update_one({"id": "p1"}, {"$set": {"images": ["https://img.example/dragon.jpg"], "description": "A <flexible> dragon & more"}}))
    r = env.client.get("/api/feeds/google-merchant.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    root = ET.fromstring(r.content)          # valid XML even with < and & in text
    items = root.findall("./channel/item")
    assert len(items) == 1                   # p2 has no image, so it's skipped
    it = items[0]
    assert it.find(f"{G}price").text == "1000.00 INR"
    assert it.find(f"{G}link").text == "https://www.ved3dcreations.com/products/p1"
    assert it.find(f"{G}description").text == "A <flexible> dragon & more"
    for tag in ("id", "title", "image_link", "availability", "condition", "brand"):
        assert it.find(f"{G}{tag}") is not None


def test_review_request_sent_once_after_two_days(env):
    h = env.make_user("u1")
    oid = place(env, h, method="cod").json()["id"]
    three_days_ago = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    env.run(env.db.orders.update_one({"id": oid}, {"$set": {"order_status": "delivered", "delivered_at": three_days_ago}}))
    fresh = place(env, h, method="cod").json()["id"]
    env.run(env.db.orders.update_one({"id": fresh}, {"$set": {"order_status": "delivered", "delivered_at": datetime.now(timezone.utc).isoformat()}}))
    env.sent.clear()
    env.run(tasks.send_review_requests()); env.run(tasks.send_review_requests())
    reviews = [m for m in env.sent if "Rate your" in m["subject"]]
    assert len(reviews) == 1 and reviews[0]["to"] == "u1@example.com" and "Dragon" in reviews[0]["html"]


def test_admin_marking_delivered_records_time(env):
    h = env.make_user("u1"); admin = env.make_user("boss", is_admin=True)
    oid = place(env, h, method="cod").json()["id"]
    env.client.put(f"/api/admin/orders/{oid}/status", headers=admin, json={"order_status": "delivered"})
    assert env.order(oid).get("delivered_at")


def test_abandoned_cart_reminder_once_per_cart_change(env):
    h = env.make_user("u1")
    env.client.post("/api/cart/add", headers=h, json={"product_id": "p1", "quantity": 2})
    old = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    env.run(env.db.carts.update_one({"user_id": "u1"}, {"$set": {"updated_at": old}}))
    env.sent.clear()
    env.run(tasks.send_abandoned_cart_reminders()); env.run(tasks.send_abandoned_cart_reminders())
    carts = [m for m in env.sent if "cart is waiting" in m["subject"]]
    assert len(carts) == 1 and "Dragon" in carts[0]["html"] and "2000.00" in carts[0]["html"]
    # a recent cart (under 24h) is left alone
    h2 = env.make_user("u2")
    env.client.post("/api/cart/add", headers=h2, json={"product_id": "p1", "quantity": 1})
    env.run(tasks.send_abandoned_cart_reminders())
    assert not [m for m in env.sent if m["to"] == "u2@example.com"]
