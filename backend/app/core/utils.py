import re
import logging
from typing import List
from .database import db

logger = logging.getLogger(__name__)

def generate_slug(name: str) -> str:
    # Convert to lowercase, replace spaces with hyphens, remove non-alphanumeric except hyphens
    slug = name.lower().strip().replace(" ", "-")
    slug = re.sub(r'[^a-z0-9-]', '', slug)
    # Remove multiple consecutive hyphens
    slug = re.sub(r'-+', '-', slug)
    return slug

async def attach_ratings_to_products(products: List[dict]):
    for prod in products:
        product_id = prod["id"]
        reviews = await db.reviews.find({"product_id": product_id}).to_list(1000)
        if reviews:
            ratings = [r["rating"] for r in reviews]
            prod["average_rating"] = sum(ratings) / len(ratings)
            prod["review_count"] = len(ratings)
        else:
            prod["average_rating"] = 0.0
            prod["review_count"] = 0

async def process_referral_reward(order: dict):
    # Check if referral program is enabled
    settings = await db.settings.find_one({}, {"referral_enabled": 1})
    if settings and not settings.get("referral_enabled", True):
        return

    # Only reward if the order is delivered and payment is confirmed
    if order.get("order_status") != "delivered":
        return
        
    if order.get("payment_status") not in ["paid", "Cash on Delivery"]:
        return

    # Check if reward already processed for this order
    if order.get("referral_reward_processed"):
        return

    user_id = order.get("user_id")
    user = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user:
        return

    referred_by = user.get("referred_by")
    if not referred_by:
        return

    # Calculate 5% reward
    reward_amount = order["total_amount"] * 0.05
    
    # Add credits to the referrer account.
    await db.users.update_one(
        {"id": referred_by},
        {"$inc": {"credits": reward_amount}}
    )
    
    # Mark referral as completed in the referrals table if it exists
    await db.referrals.update_one(
        {"referred_email": user["email"]},
        {"$set": {"status": "completed"}}
    )
    
    # Mark order as processed for referral reward
    await db.orders.update_one(
        {"id": order["id"]},
        {"$set": {"referral_reward_processed": True}}
    )
    
    logger.info(f"Referral cashback of {reward_amount} added to referrer {referred_by} for order {order['id']} (purchaser: {user_id})")


async def reverse_referral_reward(order: dict):
    # Reverse only if the reward was processed earlier.
    if not order.get("referral_reward_processed"):
        return

    user_id = order.get("user_id")
    user = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user:
        return

    referred_by = user.get("referred_by")
    if not referred_by:
        return

    reward_amount = order["total_amount"] * 0.05

    referrer = await db.users.find_one({"id": referred_by}, {"_id": 0, "credits": 1})
    if not referrer:
        return

    # Prevent negative balances due to reversals.
    current_credits = float(referrer.get("credits", 0))
    deduction = min(current_credits, reward_amount)
    if deduction <= 0:
        await db.orders.update_one(
            {"id": order["id"]},
            {"$set": {"referral_reward_processed": False}}
        )
        return

    await db.users.update_one(
        {"id": referred_by},
        {"$inc": {"credits": -deduction}}
    )

    await db.orders.update_one(
        {"id": order["id"]},
        {"$set": {"referral_reward_processed": False}}
    )

    logger.info(f"Reversed referral cashback of {deduction} from referrer {referred_by} for order {order['id']}")
