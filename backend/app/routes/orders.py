from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from typing import List
from datetime import datetime, timezone, timedelta
import logging
from ..models.schemas import Order, OrderCreate, CartItem, RazorpayOrderRequest, PaymentUpdate
from ..core.database import db
from ..core.security import get_current_user
from ..core.utils import deduct_credits, money
from ..services.notifications import notify_order_confirmed, notify_payment_failed, notify_order_cancelled
from ..services.designs import describe_items, design_prices_for_user
from ..services import coupons
from ..services.payments import (
    create_gateway_order, verify_signature, mark_order_paid, mark_order_failed,
    refund_online_payment, handle_order_cancellation, MIN_ONLINE_AMOUNT_PAISE, to_paise,
)

router = APIRouter()
logger = logging.getLogger(__name__)

CANCELLABLE_STATUSES = ["placed", "accepted"]


async def get_db_settings():
    db_settings = await db.settings.find_one({}, {"_id": 0})
    if not db_settings:
        db_settings = {"razorpay_enabled": True, "announcement_message": "", "announcement_enabled": False}
    return db_settings


def shipping_fee_for(subtotal: float, shipping_address: dict) -> float:
    city = (shipping_address.get("city") or "").lower()
    is_bangalore = "bangalore" in city or "bengaluru" in city
    shipping_limit = 500 if is_bangalore else 1500
    return 0 if subtotal >= shipping_limit else 150


async def calculate_order_breakdown(items: List[CartItem], shipping_address: dict, user_id: str) -> dict:
    """Server-side price calculation. Every product must exist, and custom letter designs
    must belong to this customer; their price was fixed when the design was measured."""
    product_ids = list({item.product_id for item in items if item.product_id})
    prices = {}
    if product_ids:
        products = await db.products.find({"id": {"$in": product_ids}}, {"_id": 0, "id": 1, "price": 1}).to_list(len(product_ids))
        prices = {p["id"]: float(p["price"]) for p in products}
    design_prices = await design_prices_for_user((i.design_id for i in items if i.design_id), user_id)

    subtotal = 0.0
    for item in items:
        if item.design_id:
            if item.design_id not in design_prices:
                raise HTTPException(status_code=400, detail="A custom letter in your cart is no longer available")
            subtotal += design_prices[item.design_id] * item.quantity
        else:
            if item.product_id not in prices:
                raise HTTPException(status_code=400, detail="Some products in your cart are no longer available")
            subtotal += prices[item.product_id] * item.quantity
    subtotal = money(subtotal)
    return {"subtotal": subtotal, "shipping": money(shipping_fee_for(subtotal, shipping_address))}


async def calculate_order_total(items: List[CartItem], shipping_address: dict, user_id: str) -> float:
    b = await calculate_order_breakdown(items, shipping_address, user_id)
    return money(b["subtotal"] + b["shipping"])


@router.post("")
async def create_order(order_data: OrderCreate, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    shipping_address = order_data.shipping_address.model_dump()

    if order_data.payment_method == "razorpay":
        db_settings = await get_db_settings()
        if not db_settings.get("razorpay_enabled", True):
            raise HTTPException(status_code=400, detail="Online payment is currently disabled")

    breakdown = await calculate_order_breakdown(order_data.items, shipping_address, current_user["id"])
    subtotal, shipping = breakdown["subtotal"], breakdown["shipping"]

    # Coupon: always re-checked here. Discount comes off the products, not shipping;
    # free-shipping still uses the full subtotal so a coupon never costs free delivery.
    coupon, discount = None, 0.0
    if order_data.coupon_code:
        try:
            coupon, discount = await coupons.evaluate(order_data.coupon_code, current_user["id"], subtotal)
        except coupons.CouponError as e:
            raise HTTPException(status_code=400, detail=str(e))

    calculated_total = money(subtotal - discount + shipping)
    credits_used = money(min(order_data.credits_used, calculated_total))
    final_total = money(calculated_total - credits_used)

    if order_data.payment_method == "razorpay" and 0 < to_paise(final_total) < MIN_ONLINE_AMOUNT_PAISE:
        raise HTTPException(status_code=400, detail="Amount is too small for online payment. Use more credits or choose Cash on Delivery.")

    if order_data.payment_method == "cod":
        payment_status = "Cash on Delivery"
    elif final_total == 0:
        payment_status = "paid"  # fully covered by credits
    else:
        payment_status = "pending"

    order = Order(
        user_id=current_user["id"],
        items=order_data.items,
        total_amount=final_total,
        shipping_address=shipping_address,
        payment_method=order_data.payment_method,
        payment_status=payment_status,
        credits_used=credits_used,
        subtotal=subtotal,
        shipping_fee=shipping,
        coupon_code=coupon["code"] if coupon else None,
        discount_amount=discount,
    )

    # Reserve the coupon use and the credits atomically; undo in reverse if a later step fails.
    if coupon:
        try:
            await coupons.redeem(coupon, current_user["id"], order.id, discount)
        except coupons.CouponError as e:
            raise HTTPException(status_code=400, detail=str(e))
    if credits_used > 0 and not await deduct_credits(current_user["id"], credits_used):
        if coupon:
            await coupons.release(order.id)
        raise HTTPException(status_code=400, detail="Insufficient credits")

    doc = order.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    try:
        await db.orders.insert_one(doc)
    except Exception:
        if credits_used > 0:
            await db.users.update_one({"id": current_user["id"]}, {"$inc": {"credits": credits_used}})
        if coupon:
            await coupons.release(order.id)
        raise
    await db.carts.delete_one({"user_id": current_user["id"]})
    design_ids = [i.design_id for i in order_data.items if i.design_id]
    if design_ids:
        await db.custom_designs.update_many(
            {"id": {"$in": design_ids}},
            {"$set": {"status": "ordered"}, "$addToSet": {"order_ids": order.id}},
        )

    if payment_status in ("Cash on Delivery", "paid"):
        doc.pop("_id", None)
        background_tasks.add_task(notify_order_confirmed, doc, current_user)
    return order


@router.post("/create-razorpay-order")
async def create_razor_order(body: RazorpayOrderRequest, current_user: dict = Depends(get_current_user)):
    """Create the Razorpay order for an existing pending order. The amount always comes
    from the stored order, never from the client."""
    db_settings = await get_db_settings()
    if not db_settings.get("razorpay_enabled", True):
        raise HTTPException(status_code=400, detail="Online payment is currently disabled")

    base_query = {"user_id": current_user["id"], "payment_method": "razorpay", "payment_status": "pending"}
    if body.order_id:
        order = await db.orders.find_one({**base_query, "id": body.order_id}, {"_id": 0})
    else:
        # Older clients don't send order_id: use the order they just created.
        recent = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        order = await db.orders.find_one(
            {**base_query, "razorpay_order_id": None, "created_at": {"$gte": recent}},
            {"_id": 0},
            sort=[("created_at", -1)],
        )
    if not order:
        raise HTTPException(status_code=404, detail="No pending order found for payment")

    try:
        rzp_order_id = await create_gateway_order(order)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create Razorpay order: {e}")
        raise HTTPException(status_code=500, detail="Failed to create payment order")

    return {"id": rzp_order_id, "amount": to_paise(order["total_amount"]), "currency": "INR", "order_id": order["id"]}


@router.put("/{order_id}/payment")
async def update_payment_status(order_id: str, payment_data: PaymentUpdate, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if payment_data.payment_status == "payment failed":
        failed = await mark_order_failed(order_id)
        if failed:
            background_tasks.add_task(notify_payment_failed, failed, current_user, "Payment was not completed or failed at the gateway.")
        return {"message": "Payment status updated successfully"}

    # payment_status == "paid": only a verified Razorpay payment for THIS order counts.
    if order.get("payment_method") != "razorpay":
        raise HTTPException(status_code=400, detail="This order is not an online payment")
    payment_id = payment_data.razorpay_payment_id
    rzp_order_id = payment_data.razorpay_order_id
    signature = payment_data.razorpay_signature
    if not (payment_id and rzp_order_id and signature):
        raise HTTPException(status_code=400, detail="Missing Razorpay payment details or signature")
    if not order.get("razorpay_order_id") or rzp_order_id != order["razorpay_order_id"]:
        raise HTTPException(status_code=400, detail="Payment does not belong to this order")
    if not verify_signature(rzp_order_id, payment_id, signature):
        logger.error(f"Razorpay signature verification failed for order {order_id}")
        raise HTTPException(status_code=400, detail="Payment verification failed")
    reused = await db.orders.find_one({"razorpay_payment_id": payment_id, "id": {"$ne": order_id}}, {"_id": 1})
    if reused:
        raise HTTPException(status_code=400, detail="Payment already used for another order")

    paid = await mark_order_paid(order_id, payment_id, signature)
    if paid:
        if paid.get("order_status") == "cancelled":
            # Paid after the customer cancelled: give the money back.
            await refund_online_payment(paid)
        else:
            background_tasks.add_task(notify_order_confirmed, paid, current_user)
    return {"message": "Payment status updated successfully"}


@router.get("")
async def get_user_orders(current_user: dict = Depends(get_current_user)):
    orders = await db.orders.find({"user_id": current_user["id"]}, {"_id": 0, "razorpay_signature": 0}).sort("created_at", -1).to_list(100)
    for order in orders:
        if isinstance(order.get("created_at"), str):
            order["created_at"] = datetime.fromisoformat(order["created_at"])
        await describe_items(order.get("items", []), with_slug=True)
    return orders


@router.get("/{order_id}")
async def get_order_details(order_id: str, current_user: dict = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0, "razorpay_signature": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if isinstance(order.get("created_at"), str):
        order["created_at"] = datetime.fromisoformat(order["created_at"])

    await describe_items(order.get("items", []), with_slug=True)
    return order


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: str, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    # Atomic: only one request can move the order to cancelled.
    result = await db.orders.update_one(
        {"id": order_id, "user_id": current_user["id"], "order_status": {"$in": CANCELLABLE_STATUSES}},
        {"$set": {"order_status": "cancelled"}},
    )
    if result.modified_count == 0:
        order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0, "order_status": 1})
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        raise HTTPException(status_code=400, detail=f"Order cannot be cancelled in {order['order_status']} state")

    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    outcome = await handle_order_cancellation(order)
    background_tasks.add_task(notify_order_cancelled, order, current_user, outcome["refund_status"], outcome["credits_refunded"])
    return {"message": "Order cancelled successfully", **outcome}
