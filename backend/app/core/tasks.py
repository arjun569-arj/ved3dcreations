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
