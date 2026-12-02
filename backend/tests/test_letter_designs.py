"""Custom letter designs: server-side pricing, cart/checkout, and admin-only print files."""
import io
import struct
import zipfile

from app.core.security import create_token
from app.services.designs import stl_volume_mm3
from tests.test_payments_and_security import env, ADDRESS  # noqa: F401  (fixture)

SITE = {"Origin": "https://lettercreation.ved3dcreations.com"}


def cube_triangles(size):
    s = size
    v = [(0, 0, 0), (s, 0, 0), (s, s, 0), (0, s, 0), (0, 0, s), (s, 0, s), (s, s, s), (0, s, s)]
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
             (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [(v[a], v[b], v[c]) for a, b, c in faces]


def cube_stl_binary(size=50.0):
    tris = cube_triangles(size)
    out = bytearray(b"\0" * 80) + struct.pack("<I", len(tris))
    for t in tris:
        out += struct.pack("<12fH", 0, 0, 0, *t[0], *t[1], *t[2], 0)
    return bytes(out)


def cube_stl_ascii(size=50.0):
    lines = ["solid cube"]
    for t in cube_triangles(size):
        lines += ["facet normal 0 0 0", "outer loop"] + [f"vertex {x} {y} {z}" for x, y, z in t] + ["endloop", "endfacet"]
    return ("\n".join(lines + ["endsolid cube"])).encode()


def package(stls=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("A-Asha-separate-parts.3mf", b"3mf")
        for name, data in (stls if stls is not None else {"stl/01-Letter_A.stl": cube_stl_binary()}).items():
            z.writestr(name, data)
        z.writestr("licence-log.txt", "ok")
    return buf.getvalue()


DESIGN_JSON = b'{"app":"themed-letter-forge","v":1,"S":{"letter":"A","name":"Asha"},"badges":[]}'
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20


def upload(env, headers, pkg=None, design=DESIGN_JSON):
    files = {"package": ("p.zip", pkg or package(), "application/zip"),
             "design": ("d.json", design, "application/json"),
             "preview": ("p.png", PNG, "image/png")}
    return env.client.post("/api/designs", files=files, headers=headers)


def cookie_for(env, uid):
    env.make_user(uid)
    env.client.cookies.set("ved3d_session", create_token(uid, f"{uid}@example.com"))


def test_stl_volume_binary_and_ascii_agree():
    assert stl_volume_mm3(cube_stl_binary()) == 125000
    assert abs(stl_volume_mm3(cube_stl_ascii()) - 125000) < 1e-6


def test_design_priced_on_server_and_added_to_cart(env):
    cookie_for(env, "u1")
    r = upload(env, SITE)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["grams"] == 62.0 and d["price"] == 155.0  # 125 cm³ × 1.24 × 0.4 × ₹2.5
    assert d["name"] == "Custom letter: A · Asha"
    cart = env.run(env.db.carts.find_one({"user_id": "u1"}))
    assert cart["items"] == [{"product_id": None, "design_id": d["id"], "quantity": 1, "color": None, "note": None}]


def test_cookie_requires_our_own_site(env):
    cookie_for(env, "u1")
    assert upload(env, {"Origin": "https://evil.example"}).status_code == 403
    assert upload(env, {}).status_code == 403
    env.client.cookies.clear()
    assert upload(env, SITE).status_code == 401


def test_me_reports_admin_flag(env):
    cookie_for(env, "u1")
    assert env.client.get("/api/designs/me", headers=SITE).json()["is_admin"] is False
    env.make_user("boss", is_admin=True)
    env.client.cookies.set("ved3d_session", create_token("boss", "boss@example.com", True))
    assert env.client.get("/api/designs/me", headers=SITE).json()["is_admin"] is True


def test_rejects_bad_packages(env):
    cookie_for(env, "u1")
    assert upload(env, SITE, pkg=b"not a zip").status_code == 400
    assert upload(env, SITE, pkg=package(stls={})).status_code == 400
    assert upload(env, SITE, design=b"{}").status_code == 400


def test_checkout_charges_design_price_and_marks_ordered(env):
    cookie_for(env, "u1")
    design_id = upload(env, SITE).json()["id"]
    h = {"Authorization": f"Bearer {create_token('u1', 'u1@example.com')}"}
    r = env.client.post("/api/orders", headers=h, json={
        "items": [{"design_id": design_id, "quantity": 2}], "payment_method": "cod", "shipping_address": ADDRESS})
    assert r.status_code == 200, r.text
    assert r.json()["total_amount"] == 460  # 2 × ₹155 + ₹150 shipping
    design = env.run(env.db.custom_designs.find_one({"id": design_id}))
    assert design["status"] == "ordered" and design["order_ids"] == [r.json()["id"]]

    item = env.client.get("/api/orders", headers=h).json()[0]["items"][0]
    assert item["product_name"] == "Custom letter: A · Asha" and item["product_price"] == 155
    assert item["product_image"].endswith(f"/api/designs/{design_id}/preview")


def test_cannot_buy_someone_elses_design(env):
    cookie_for(env, "owner")
    design_id = upload(env, SITE).json()["id"]
    thief = env.make_user("thief")
    r = env.client.post("/api/orders", headers=thief, json={
        "items": [{"design_id": design_id, "quantity": 1}], "payment_method": "cod", "shipping_address": ADDRESS})
    assert r.status_code == 400
    assert env.client.post("/api/cart/add", headers=thief, json={"design_id": design_id, "quantity": 1}).status_code == 404


def test_only_admin_downloads_print_files(env):
    cookie_for(env, "u1")
    pkg = package()
    design_id = upload(env, SITE, pkg=pkg).json()["id"]
    env.client.cookies.clear()
    customer = {"Authorization": f"Bearer {create_token('u1', 'u1@example.com')}"}
    admin = env.make_user("boss", is_admin=True)
    assert env.client.get(f"/api/admin/designs/{design_id}/package", headers=customer).status_code == 403
    r = env.client.get(f"/api/admin/designs/{design_id}/package", headers=admin)
    assert r.status_code == 200 and r.content == pkg
    assert "attachment" in r.headers["content-disposition"] and "print-files.zip" in r.headers["content-disposition"]
    r = env.client.get(f"/api/admin/designs/{design_id}/design", headers=admin)
    assert r.status_code == 200 and r.content == DESIGN_JSON
    # Summary and preview are public (for the cart page)
    assert env.client.get(f"/api/designs/{design_id}").json()["price"] == 155
    assert env.client.get(f"/api/designs/{design_id}/preview").content == PNG


def test_cart_update_and_remove_design_item(env):
    cookie_for(env, "u1")
    design_id = upload(env, SITE).json()["id"]
    env.client.cookies.clear()
    h = {"Authorization": f"Bearer {create_token('u1', 'u1@example.com')}"}
    assert env.client.put("/api/cart/update", headers=h, json={"design_id": design_id, "quantity": 3}).status_code == 200
    assert env.client.get("/api/cart", headers=h).json()["items"][0]["quantity"] == 3
    assert env.client.delete(f"/api/cart/item/design:{design_id}", headers=h).status_code == 200
    assert env.client.get("/api/cart", headers=h).json()["items"] == []


def test_quantity_and_note_go_into_the_cart(env):
    cookie_for(env, "u1")
    files = {"package": ("p.zip", package(), "application/zip"), "design": ("d.json", DESIGN_JSON, "application/json")}
    r = env.client.post("/api/designs", files=files, headers=SITE,
                        data={"quantity": "3", "note": "  Gift for Madhav's\n birthday -  please wrap  "})
    assert r.status_code == 200, r.text
    item = env.run(env.db.carts.find_one({"user_id": "u1"}))["items"][0]
    assert item["quantity"] == 3 and item["note"] == "Gift for Madhav's birthday - please wrap"
    bad = env.client.post("/api/designs", files=files, headers=SITE, data={"quantity": "50"})
    assert bad.status_code == 400
