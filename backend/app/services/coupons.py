"""Coupon codes: validation, redemption and release.

The server always recalculates the discount when an order is placed; the
checkout preview (/api/coupons/validate) is only a convenience for the shopper.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple

from pymongo import ReturnDocument

from ..core.database import db
from ..core.utils import money

COUNTED_PAYMENT_STATUSES = ["paid", "Cash on Delivery"]


class CouponError(ValueError):
    """Message is safe to show the shopper."""


def normalize(code: Optional[str]) -> str:
    return (code or "").strip().upper()


def _parse_expiry(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if len(value) <= 10:  # a plain date means "until the end of that day"
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def discount_for(coupon: dict, subtotal: float) -> float:
    if coupon["kind"] == "percent":
        amount = subtotal * float(coupon["value"]) / 100.0
        if coupon.get("max_discount"):
            amount = min(amount, float(coupon["max_discount"]))
    else:
        amount = float(coupon["value"])
    return money(min(amount, subtotal))


async def evaluate(code: str, user_id: str, subtotal: float) -> Tuple[dict, float]:
    """Returns (coupon, discount) or raises CouponError with a shopper-friendly reason."""
    code = normalize(code)
    coupon = await db.coupons.find_one({"code": code}, {"_id": 0})
    if not coupon or not coupon.get("active", True):
        raise CouponError("This coupon code isn't valid.")
    expiry = _parse_expiry(coupon.get("expires_at"))
    if expiry and expiry < datetime.now(timezone.utc):
        raise CouponError("This coupon has expired.")
    if coupon.get("usage_limit") and coupon.get("used_count", 0) >= coupon["usage_limit"]:
        raise CouponError("This coupon has been fully used.")
    if subtotal < float(coupon.get("min_order") or 0):
        raise CouponError(f"Add items worth ₹{float(coupon['min_order']) - subtotal:.2f} more to use this coupon.")
    if coupon.get("first_order_only"):
        previous = await db.orders.count_documents({
            "user_id": user_id,
            "payment_status": {"$in": COUNTED_PAYMENT_STATUSES},
            "order_status": {"$ne": "cancelled"},
        })
        if previous:
            raise CouponError("This coupon is only for your first order.")
    used_by_me = await db.coupon_redemptions.count_documents({"coupon_id": coupon["id"], "user_id": user_id, "status": "active"})
    if used_by_me >= int(coupon.get("per_user_limit") or 1):
        raise CouponError("You've already used this coupon.")
    discount = discount_for(coupon, subtotal)
    if discount <= 0:
        raise CouponError("This coupon doesn't apply to your cart.")
    return coupon, discount


async def redeem(coupon: dict, user_id: str, order_id: str, discount: float):
    """Atomically take one use of the coupon. Raises CouponError if it ran out meanwhile."""
    query = {"id": coupon["id"], "active": True}
    if coupon.get("usage_limit"):
        query["used_count"] = {"$lt": coupon["usage_limit"]}
    taken = await db.coupons.find_one_and_update(query, {"$inc": {"used_count": 1}}, return_document=ReturnDocument.AFTER)
    if not taken:
        raise CouponError("This coupon has just run out.")
    await db.coupon_redemptions.insert_one({
        "id": str(uuid.uuid4()), "coupon_id": coupon["id"], "code": coupon["code"], "user_id": user_id,
        "order_id": order_id, "discount": discount, "status": "active",
        "created_at": datetime.now(timezone.utc).isoformat(),
    })


async def release(order_id: str):
    """Give the use back when an order's payment fails or it is cancelled (once)."""
    red = await db.coupon_redemptions.find_one_and_update(
        {"order_id": order_id, "status": "active"}, {"$set": {"status": "released"}}, projection={"_id": 0},
    )
    if red:
        await db.coupons.update_one({"id": red["coupon_id"], "used_count": {"$gt": 0}}, {"$inc": {"used_count": -1}})


async def reclaim(order_id: str):
    """A failed order that later turns out paid keeps its discount, so count the use again."""
    red = await db.coupon_redemptions.find_one_and_update(
        {"order_id": order_id, "status": "released"}, {"$set": {"status": "active"}}, projection={"_id": 0},
    )
    if red:
        await db.coupons.update_one({"id": red["coupon_id"]}, {"$inc": {"used_count": 1}})
