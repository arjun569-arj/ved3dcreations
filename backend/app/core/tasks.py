import asyncio
import logging
from datetime import datetime, timezone, timedelta
from xml.sax.saxutils import escape as xml_escape
from .database import db
from .config import settings

logger = logging.getLogger(__name__)

STALE_PAYMENT_MINUTES = 30
CLEANUP_INTERVAL_SECONDS = 15 * 60


async def build_sitemap_xml() -> str:
    base_url = settings.BASE_URL.rstrip("/")
    urls = [
        (f"{base_url}/", "1.0"),
        (f"{base_url}/products", "0.9"),
        (f"{base_url}/contact", "0.6"),
        (f"{base_url}/letter-studio", "0.9"),
    ]
    products = await db.products.find({}, {"_id": 0, "slug": 1}).to_list(5000)
    urls += [(f"{base_url}/products/{p['slug']}", "0.8") for p in products if p.get("slug")]
    categories = await db.categories.find({}, {"_id": 0, "id": 1, "slug": 1}).to_list(500)
    urls += [(f"{base_url}/products?category={c.get('slug') or c['id']}", "0.7") for c in categories]

    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, priority in urls:
        lines += ["  <url>", f"    <loc>{xml_escape(loc)}</loc>", f"    <priority>{priority}</priority>", "  </url>"]
    lines.append("</urlset>")
    return "\n".join(lines)


async def process_stale_payment(order: dict):
    """Resolve an online order whose payment never got confirmed by the browser."""
    # Imported here to avoid a circular import (services import core).
    from ..services.payments import find_captured_payment, mark_order_paid, mark_order_failed, refund_online_payment
    from ..services.notifications import notify_order_confirmed, notify_payment_failed

    user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0, "password": 0})

    if order.get("razorpay_order_id"):
        try:
            payment = await find_captured_payment(order["razorpay_order_id"])
        except Exception:
            return  # Razorpay unreachable: leave pending and retry next cycle.
        if payment:
            paid = await mark_order_paid(order["id"], payment["id"])
            if paid:
                logger.info(f"Stale order {order['id']} was actually paid; marked paid")
                if paid.get("order_status") == "cancelled":
                    await refund_online_payment(paid)
                elif user:
                    await notify_order_confirmed(paid, user)
            return

    failed = await mark_order_failed(order["id"])
    if failed:
        logger.info(f"Marked stale order {order['id']} as payment failed")
        if user and user.get("email"):
            try:
                await notify_payment_failed(failed, user, "Automatically marked as failed due to inactivity.")
            except Exception as e:
                logger.error(f"Failed to send cleanup failure email: {e}")


async def cleanup_pending_orders():
    while True:
        try:
            threshold = (datetime.now(timezone.utc) - timedelta(minutes=STALE_PAYMENT_MINUTES)).isoformat()
            cursor = db.orders.find({
                "payment_status": "pending",
                "payment_method": "razorpay",
                "created_at": {"$lt": threshold},
            }, {"_id": 0})
            async for order in cursor:
                try:
                    await process_stale_payment(order)
                except Exception as e:
                    logger.error(f"Error resolving stale order {order.get('id')}: {e}")
        except Exception as e:
            logger.error(f"Error in cleanup_pending_orders task: {e}")
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)


REVIEW_DELAY_DAYS = 2
REVIEW_MAX_AGE_DAYS = 30
CART_REMINDER_AFTER_HOURS = 24
CART_REMINDER_MAX_AGE_DAYS = 7
CUSTOMER_EMAIL_INTERVAL_SECONDS = 30 * 60
EMAIL_BATCH = 50


async def send_review_requests():
    """Ask for a review a couple of days after delivery (once per order)."""
    from ..services.designs import describe_items
    from ..services.notifications import notify_review_request
    now = datetime.now(timezone.utc)
    cursor = db.orders.find({
        "order_status": "delivered",
        "delivered_at": {"$lte": (now - timedelta(days=REVIEW_DELAY_DAYS)).isoformat(),
                         "$gte": (now - timedelta(days=REVIEW_MAX_AGE_DAYS)).isoformat()},
        "review_requested": {"$ne": True},
    }, {"_id": 0}).limit(EMAIL_BATCH)
    async for order in cursor:
        claimed = await db.orders.update_one({"id": order["id"], "review_requested": {"$ne": True}}, {"$set": {"review_requested": True}})
        if not claimed.modified_count:
            continue
        user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0, "password": 0})
        if user and user.get("email"):
            await describe_items(order.get("items", []))
            await notify_review_request(order, user)


async def send_abandoned_cart_reminders():
    """One reminder per cart change, 24h after the cart was last touched."""
    from ..services.designs import describe_items
    from ..services.notifications import notify_abandoned_cart
    now = datetime.now(timezone.utc)
    cursor = db.carts.find({
        "items.0": {"$exists": True},
        "updated_at": {"$lte": (now - timedelta(hours=CART_REMINDER_AFTER_HOURS)).isoformat(),
                       "$gte": (now - timedelta(days=CART_REMINDER_MAX_AGE_DAYS)).isoformat()},
    }, {"_id": 0}).limit(EMAIL_BATCH * 4)
    sent = 0
    async for cart in cursor:
        if sent >= EMAIL_BATCH:
            break
        if cart.get("reminded_at") == cart["updated_at"]:
            continue  # already reminded about this version of the cart
        claimed = await db.carts.update_one(
            {"user_id": cart["user_id"], "updated_at": cart["updated_at"], "reminded_at": {"$ne": cart["updated_at"]}},
            {"$set": {"reminded_at": cart["updated_at"]}},
        )
        if not claimed.modified_count:
            continue
        user = await db.users.find_one({"id": cart["user_id"]}, {"_id": 0, "password": 0})
        if not user or not user.get("email") or user.get("is_admin"):
            continue
        items = await describe_items([dict(i) for i in cart["items"]])
        await notify_abandoned_cart(user, items)
        sent += 1


async def customer_emails_loop():
    while True:
        for job in (send_review_requests, send_abandoned_cart_reminders):
            try:
                await job()
            except Exception as e:
                logger.error(f"{job.__name__} failed: {e}")
        await asyncio.sleep(CUSTOMER_EMAIL_INTERVAL_SECONDS)


def _plain(text: str, limit: int = 4900) -> str:
    return " ".join(str(text or "").split())[:limit]


async def build_merchant_feed_xml() -> str:
    """Google Merchant Center feed (RSS 2.0 + g: namespace) for free Shopping listings."""
    base = settings.BASE_URL.rstrip("/")
    cats = {c["id"]: c.get("name", "") async for c in db.categories.find({}, {"_id": 0, "id": 1, "name": 1})}
    items = []
    async for p in db.products.find({}, {"_id": 0}):
        if not p.get("slug") or not p.get("images"):
            continue  # Merchant Center rejects items without a page or image
        image = p["images"][0] if str(p["images"][0]).startswith("http") else f"{base}{p['images'][0]}"
        extra = "".join(f"<g:additional_image_link>{xml_escape(i)}</g:additional_image_link>" for i in p["images"][1:10] if str(i).startswith("http"))
        items.append(f"""  <item>
    <g:id>{xml_escape(p['id'])}</g:id>
    <g:title>{xml_escape(_plain(p.get('name'), 150))}</g:title>
    <g:description>{xml_escape(_plain(p.get('description')) or _plain(p.get('name')))}</g:description>
    <g:link>{xml_escape(f"{base}/products/{p['slug']}")}</g:link>
    <g:image_link>{xml_escape(image)}</g:image_link>{extra}
    <g:availability>in_stock</g:availability>
    <g:price>{float(p.get('price', 0)):.2f} INR</g:price>
    <g:condition>new</g:condition>
    <g:brand>Ved3D Creations</g:brand>
    <g:identifier_exists>no</g:identifier_exists>
    <g:product_type>{xml_escape(cats.get(p.get('category_id'), '3D printed products'))}</g:product_type>
  </item>""")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n<channel>\n'
            f"  <title>Ved3D Creations</title>\n  <link>{xml_escape(base)}</link>\n"
            "  <description>Custom 3D printed products, designed and printed in India</description>\n"
            + "\n".join(items) + "\n</channel>\n</rss>")
