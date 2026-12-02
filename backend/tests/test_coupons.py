"""Coupon codes: server-side validation, limits, totals and release on failure/cancel."""
from tests.test_payments_and_security import env, ADDRESS, place  # noqa: F401  (fixture + helpers)


def make_coupon(env, admin, **kw):
    body = {"code": "WELCOME10", "kind": "percent", "value": 10, **kw}
    r = env.client.post("/api/admin/coupons", headers=admin, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def order_with(env, h, code, items=None, method="cod", credits=0):
    return place(env, h, items=items, method=method, credits=credits, coupon_code=code)


def test_percent_coupon_reduces_products_not_shipping(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin)
    h = env.make_user("u1")
    r = order_with(env, h, "welcome10")  # case-insensitive
    assert r.status_code == 200, r.text
    o = r.json()
    # ₹1000 product: −₹100 coupon, +₹150 shipping (outside Bangalore, under ₹1500)
    assert (o["subtotal"], o["discount_amount"], o["shipping_fee"], o["total_amount"]) == (1000, 100, 150, 1050)
    assert o["coupon_code"] == "WELCOME10"


def test_free_shipping_uses_full_subtotal(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin, code="BIG", value=20)
    h = env.make_user("u1")
    o = order_with(env, h, "BIG", items=[{"product_id": "p1", "quantity": 2}]).json()
    assert o["shipping_fee"] == 0 and o["total_amount"] == 1600  # ₹2000 − 20%, still free shipping


def test_cap_flat_min_order_expiry(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin, code="CAP", value=50, max_discount=200)
    make_coupon(env, admin, code="FLAT75", kind="flat", value=75)
    make_coupon(env, admin, code="MIN2K", value=10, min_order=2000)
    make_coupon(env, admin, code="OLD", value=10, expires_at="2020-01-01")
    h = env.make_user("u1", )
    assert order_with(env, h, "CAP").json()["discount_amount"] == 200
    assert order_with(env, env.make_user("u2"), "FLAT75").json()["discount_amount"] == 75
    r = order_with(env, env.make_user("u3"), "MIN2K")
    assert r.status_code == 400 and "more to use this coupon" in r.json()["detail"]
    r = order_with(env, env.make_user("u4"), "OLD")
    assert r.status_code == 400 and "expired" in r.json()["detail"]
    assert order_with(env, env.make_user("u5"), "NOPE").status_code == 400


def test_one_use_per_customer_and_total_limit(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin, code="ONCE")
    make_coupon(env, admin, code="TWO", usage_limit=2, per_user_limit=5)
    h = env.make_user("u1")
    assert order_with(env, h, "ONCE").status_code == 200
    r = order_with(env, h, "ONCE")
    assert r.status_code == 400 and "already used" in r.json()["detail"]
    assert order_with(env, env.make_user("a"), "TWO").status_code == 200
    assert order_with(env, env.make_user("b"), "TWO").status_code == 200
    r = order_with(env, env.make_user("c"), "TWO")
    assert r.status_code == 400 and "fully used" in r.json()["detail"]


def test_first_order_only(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin, code="FIRST", first_order_only=True)
    h = env.make_user("u1")
    assert place(env, h, method="cod").status_code == 200   # a normal first order
    r = order_with(env, h, "FIRST")
    assert r.status_code == 400 and "first order" in r.json()["detail"]
    assert order_with(env, env.make_user("new"), "FIRST").status_code == 200


def test_coupon_then_credits_and_razorpay_amount(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin)
    h = env.make_user("u1", credits=50)
    o = order_with(env, h, "WELCOME10", method="razorpay", credits=50).json()
    assert o["total_amount"] == 1000  # 1000 − 100 + 150 − 50 credits
    env.client.post("/api/orders/create-razorpay-order", headers=h, json={"order_id": o["id"]})
    assert env.rzp.created[-1]["amount"] == 100000


def test_failed_payment_and_cancel_give_the_use_back(env):
    admin = env.make_user("boss", is_admin=True)
    make_coupon(env, admin, code="ONCE", usage_limit=1)
    h = env.make_user("u1")
    oid = order_with(env, h, "ONCE", method="razorpay").json()["id"]
    env.client.put(f"/api/orders/{oid}/payment", headers=h, json={"payment_status": "payment failed"})
    coupon = env.run(env.db.coupons.find_one({"code": "ONCE"}))
    assert coupon["used_count"] == 0
    oid2 = order_with(env, h, "ONCE").json()["id"]           # usable again
    assert env.run(env.db.coupons.find_one({"code": "ONCE"}))["used_count"] == 1
    env.client.post(f"/api/orders/{oid2}/cancel", headers=h)
    assert env.run(env.db.coupons.find_one({"code": "ONCE"}))["used_count"] == 0
    env.client.post(f"/api/orders/{oid2}/cancel", headers=h)  # second cancel can't release twice
    assert env.run(env.db.coupons.find_one({"code": "ONCE"}))["used_count"] == 0


def test_validate_endpoint_and_admin_only_management(env):
    admin = env.make_user("boss", is_admin=True)
    created = make_coupon(env, admin)
    h = env.make_user("u1")
    r = env.client.post("/api/coupons/validate", headers=h, json={"code": "welcome10", "items": [{"product_id": "p1", "quantity": 1}]})
    assert r.status_code == 200 and r.json()["discount"] == 100
    assert env.client.post("/api/admin/coupons", headers=h, json={"code": "HACK", "kind": "flat", "value": 999}).status_code == 403
    assert env.client.post("/api/admin/coupons", headers=admin, json={"code": "WELCOME10", "kind": "flat", "value": 5}).status_code == 400
    assert env.client.post("/api/admin/coupons", headers=admin, json={"code": "X99", "kind": "percent", "value": 95}).status_code == 422
    r = env.client.put(f"/api/admin/coupons/{created['id']}", headers=admin, json={"code": "WELCOME10", "kind": "percent", "value": 10, "active": False})
    assert r.status_code == 200 and r.json()["active"] is False
    assert env.client.post("/api/coupons/validate", headers=h, json={"code": "WELCOME10", "items": [{"product_id": "p1", "quantity": 1}]}).status_code == 400
