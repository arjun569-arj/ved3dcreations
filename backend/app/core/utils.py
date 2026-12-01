import re
import logging
from typing import List
from pymongo import ReturnDocument
from .database import db

logger = logging.getLogger(__name__)

REFERRAL_REWARD_RATE = 0.05
REWARDABLE_PAYMENT_STATUSES = ["paid", "Cash on Delivery"]


def generate_slug(name: str) -> str:
    # Convert to lowercase, replace spaces with hyphens, remove non-alphanumeric except hyphens
    slug = name.lower().strip().replace(" ", "-")
    slug = re.sub(r'[^a-z0-9-]', '', slug)
    # Remove multiple consecutive hyphens
    slug = re.sub(r'-+', '-', slug)
    return slug


def money(value) -> float:
    return round(float(value or 0), 2)


async def attach_ratings_to_products(products: List[dict]):
    """Attach average_rating/review_count using a single aggregation query."""
    if not products:
        return
    ids = [p["id"] for p in products]
    stats = {}
    async for row in db.reviews.aggregate([
        {"$match": {"product_id": {"$in": ids}}},
        {"$group": {"_id": "$product_id", "avg": {"$avg": "$rating"}, "count": {"$sum": 1}}},
    ]):
        stats[row["_id"]] = row
    for prod in products:
        row = stats.get(prod["id"])
        prod["average_rating"] = float(row["avg"]) if row else 0.0
        prod["review_count"] = int(row["count"]) if row else 0


# --- Credits -----------------------------------------------------------------

async def deduct_credits(user_id: str, amount: float) -> bool:
    """Atomically deduct credits only if the balance covers it. Returns success."""
    amount = money(amount)
    if amount <= 0:
        return True
    result = await db.users.update_one(
        {"id": user_id, "credits": {"$gte": amount}},
        {"$inc": {"credits": -amount}},
    )
    return result.modified_count == 1


async def refund_order_credits(order_id: str) -> float:
    """Return an order's credits to its customer exactly once."""
    order = await db.orders.find_one_and_update(
        {"id": order_id, "credits_used": {"$gt": 0}, "credits_refunded": {"$ne": True}},
        {"$set": {"credits_refunded": True}},
        projection={"_id": 0, "user_id": 1, "credits_used": 1},
    )
    if not order:
        return 0.0
    amount = money(order["credits_used"])
    await db.users.update_one({"id": order["user_id"]}, {"$inc": {"credits": amount}})
    logger.info(f"Refunded {amount} credits to user {order['user_id']} for order {order_id}")
    return amount


async def reclaim_order_credits(order_id: str) -> bool:
    """Re-deduct credits that were refunded when a failed order later turns out paid."""
    order = await db.orders.find_one_and_update(
        {"id": order_id, "credits_used": {"$gt": 0}, "credits_refunded": True},
        {"$set": {"credits_refunded": False}},
        projection={"_id": 0, "user_id": 1, "credits_used": 1},
    )
    if not order:
        return True
    if await deduct_credits(order["user_id"], order["credits_used"]):
        return True
    await db.orders.update_one({"id": order_id}, {"$set": {"credits_reclaim_failed": True}})
    logger.warning(f"Could not reclaim {order['credits_used']} credits for order {order_id}; flagged for admin review")
    return False


# --- Referral rewards ----------------------------------------------------------

async def _referral_enabled() -> bool:
    settings = await db.settings.find_one({}, {"referral_enabled": 1})
    return not settings or settings.get("referral_enabled", True)


async def process_referral_reward(order: dict):
    if not order or not await _referral_enabled():
        return
    if order.get("order_status") != "delivered":
        return
    if order.get("payment_status") not in REWARDABLE_PAYMENT_STATUSES:
        return
    if order.get("referral_reward_processed"):
        return

    user = await db.users.find_one({"id": order.get("user_id")}, {"_id": 0, "referred_by": 1, "email": 1})
    referred_by = user.get("referred_by") if user else None
    if not referred_by:
        return

    reward_amount = money(order["total_amount"] * REFERRAL_REWARD_RATE)

    # Claim the reward atomically so concurrent calls can't pay it twice.
    claimed = await db.orders.find_one_and_update(
        {
            "id": order["id"],
            "order_status": "delivered",
            "payment_status": {"$in": REWARDABLE_PAYMENT_STATUSES},
            "referral_reward_processed": {"$ne": True},
        },
        {"$set": {
            "referral_reward_processed": True,
            "referral_reward_amount": reward_amount,
            "referral_referrer_id": referred_by,
        }},
    )
    if not claimed:
        return

    await db.users.update_one({"id": referred_by}, {"$inc": {"credits": reward_amount}})
    await db.referrals.update_one({"referred_email": user["email"]}, {"$set": {"status": "completed"}})
    logger.info(f"Referral cashback of {reward_amount} added to referrer {referred_by} for order {order['id']}")


async def reverse_referral_reward(order: dict):
    if not order:
        return
    claimed = await db.orders.find_one_and_update(
        {"id": order["id"], "referral_reward_processed": True},
        {"$set": {"referral_reward_processed": False}},
        return_document=ReturnDocument.BEFORE,
    )
    if not claimed:
        return

    referred_by = claimed.get("referral_referrer_id")
    if not referred_by:
        user = await db.users.find_one({"id": claimed.get("user_id")}, {"_id": 0, "referred_by": 1})
        referred_by = user.get("referred_by") if user else None
    if not referred_by:
        return

    reward_amount = money(claimed.get("referral_reward_amount") or claimed["total_amount"] * REFERRAL_REWARD_RATE)
    referrer = await db.users.find_one({"id": referred_by}, {"_id": 0, "credits": 1})
    if not referrer:
        return
    # Never push the referrer's balance below zero.
    deduction = money(min(float(referrer.get("credits", 0)), reward_amount))
    if deduction > 0:
        await db.users.update_one({"id": referred_by}, {"$inc": {"credits": -deduction}})
    logger.info(f"Reversed referral cashback of {deduction} from referrer {referred_by} for order {order['id']}")
