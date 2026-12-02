"""Payment state transitions. Each transition is a single conditional DB update,
so concurrent or repeated requests can't apply it twice."""
import asyncio
import logging
from typing import Optional
from pymongo import ReturnDocument
from ..core.database import db
from ..core.razorpay_client import razorpay_client
from ..core.utils import refund_order_credits, reclaim_order_credits, reverse_referral_reward, money
from .notifications import notify_admins_refund_failed
from . import coupons

logger = logging.getLogger(__name__)

MIN_ONLINE_AMOUNT_PAISE = 100  # Razorpay minimum is ₹1


def to_paise(amount: float) -> int:
    return int(round(money(amount) * 100))


async def create_gateway_order(order: dict) -> str:
    """Create (or reuse) the Razorpay order bound to this order, for the server-computed amount."""
    if order.get("razorpay_order_id"):
        return order["razorpay_order_id"]
    amount_paise = to_paise(order["total_amount"])
    if amount_paise < MIN_ONLINE_AMOUNT_PAISE:
        raise ValueError("Amount too small for online payment")
    rzp_order = await asyncio.to_thread(razorpay_client.order.create, {
        "amount": amount_paise,
        "currency": "INR",
        "payment_capture": 1,
        "receipt": order["id"][:40],
        "notes": {"order_id": order["id"]},
    })
    rzp_order_id = rzp_order["id"]
    # Bind it to the order only if no other request bound one first.
    bound = await db.orders.find_one_and_update(
        {"id": order["id"], "razorpay_order_id": None},
        {"$set": {"razorpay_order_id": rzp_order_id}},
        return_document=ReturnDocument.AFTER,
    )
    if bound:
        return rzp_order_id
    current = await db.orders.find_one({"id": order["id"]}, {"_id": 0, "razorpay_order_id": 1})
    return current["razorpay_order_id"]


def verify_signature(rzp_order_id: str, payment_id: str, signature: str) -> bool:
    try:
        razorpay_client.utility.verify_payment_signature({
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        })
        return True
    except Exception:
        return False


async def mark_order_paid(order_id: str, payment_id: str, signature: Optional[str] = None) -> Optional[dict]:
    """Move a pending/failed order to paid. Returns the updated order, or None if it was
    already paid (so callers can skip duplicate confirmations)."""
    fields = {"payment_status": "paid", "razorpay_payment_id": payment_id}
    if signature:
        fields["razorpay_signature"] = signature
    before = await db.orders.find_one_and_update(
        {"id": order_id, "payment_method": "razorpay", "payment_status": {"$in": ["pending", "payment failed"]}},
        {"$set": fields},
        projection={"_id": 0},
        return_document=ReturnDocument.BEFORE,
    )
    if not before:
        return None
    if before.get("payment_status") == "payment failed":
        # Credits and the coupon use were returned when it failed; take them back now that it's paid.
        await reclaim_order_credits(order_id)
        await coupons.reclaim(order_id)
    before.update(fields)
    return before


async def mark_order_failed(order_id: str) -> Optional[dict]:
    """Move a pending order to failed and return its credits. None if it wasn't pending."""
    before = await db.orders.find_one_and_update(
        {"id": order_id, "payment_status": "pending"},
        {"$set": {"payment_status": "payment failed"}},
        projection={"_id": 0},
        return_document=ReturnDocument.BEFORE,
    )
    if not before:
        return None
    await refund_order_credits(order_id)
    await coupons.release(order_id)
    before["payment_status"] = "payment failed"
    return before


async def find_captured_payment(rzp_order_id: str) -> Optional[dict]:
    """Ask Razorpay whether this order actually received a captured payment."""
    try:
        result = await asyncio.to_thread(razorpay_client.order.payments, rzp_order_id)
    except Exception as e:
        logger.error(f"Could not fetch payments for {rzp_order_id}: {e}")
        raise
    for payment in result.get("items", []):
        if payment.get("status") == "captured":
            return payment
    return None


async def refund_online_payment(order: dict) -> Optional[str]:
    """Refund a paid Razorpay order once. Returns 'refunded', 'failed', or None if not applicable."""
    claimed = await db.orders.find_one_and_update(
        {
            "id": order["id"],
            "payment_method": "razorpay",
            "payment_status": "paid",
            "refund_status": {"$exists": False},
        },
        {"$set": {"refund_status": "processing"}},
        projection={"_id": 0},
    )
    if not claimed:
        return None
    try:
        refund = await asyncio.to_thread(
            razorpay_client.payment.refund,
            claimed["razorpay_payment_id"],
            {"amount": to_paise(claimed["total_amount"])},
        )
        await db.orders.update_one(
            {"id": order["id"]},
            {"$set": {"refund_status": "refunded", "refund_id": refund.get("id"), "payment_status": "refunded"}},
        )
        logger.info(f"Refunded Razorpay payment for order {order['id']}")
        return "refunded"
    except Exception as e:
        logger.error(f"Razorpay refund failed for order {order['id']}: {e}")
        await db.orders.update_one({"id": order["id"]}, {"$set": {"refund_status": "failed"}})
        await notify_admins_refund_failed(claimed, str(e))
        return "failed"


async def handle_order_cancellation(order: dict) -> dict:
    """Side effects after an order is cancelled: credits, online refund, referral reversal."""
    credits_refunded = await refund_order_credits(order["id"])
    await coupons.release(order["id"])
    refund_status = await refund_online_payment(order)
    await reverse_referral_reward(order)
    return {"credits_refunded": credits_refunded, "refund_status": refund_status}
