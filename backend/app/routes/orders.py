from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from typing import List, Optional
from datetime import datetime, timezone
import os
import uuid
import logging
from ..models.schemas import Order, OrderCreate, CartItem
from ..core.database import db
from ..core.security import get_current_user
from ..core.razorpay_client import razorpay_client
from ..core.config import settings
from ..services.email import send_email

router = APIRouter()
logger = logging.getLogger(__name__)

async def get_db_settings():
    db_settings = await db.settings.find_one({}, {"_id": 0})
    if not db_settings:
        db_settings = {
            "razorpay_enabled": True,
            "announcement_message": "",
            "announcement_enabled": False
        }
    return db_settings

async def calculate_order_total(items: List[CartItem], shipping_address: dict):
    subtotal = 0
    product_ids = [item.product_id for item in items]
    products_cursor = db.products.find({"id": {"$in": product_ids}}, {"id": 1, "price": 1})
    products_map = {p["id"]: p["price"] for p in await products_cursor.to_list(len(product_ids))}
    
    for item in items:
        price = products_map.get(item.product_id, 0)
        subtotal += price * item.quantity
    
    city = shipping_address.get("city", "").lower()
    is_bangalore = "bangalore" in city or "bengaluru" in city
    shipping_limit = 500 if is_bangalore else 1500
    
    shipping_fee = 0 if subtotal >= shipping_limit else 150
    return subtotal + shipping_fee

async def send_order_notifications(order: Order, current_user: dict, populated_items: List[dict]):
    # Send notification to admins
    try:
        admin_emails = os.environ.get('ADMIN_EMAILS', 'ved3dcreations@gmail.com,arjun569@gmail.com').split(',')
        admin_order_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #8b5cf6;">New Order Received! 💰</h2>
                <p>A new order has been placed by {current_user['name']} ({current_user['email']}).</p>
                
                <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Order Details</h3>
                    <p><strong>Order ID:</strong> {order.id.upper()}</p>
                    <p><strong>Total Amount:</strong> ₹{order.total_amount:.2f}</p>
                    <p><strong>Payment Method:</strong> {order.payment_method.upper()}</p>
                    <p><strong>Payment Status:</strong> {order.payment_status}</p>
                </div>
                
                {f'''
                <div style="background-color: #fff4e5; padding: 20px; border-radius: 10px; margin: 20px 0; border: 1px solid #ffd599;">
                    <h3 style="margin-top: 0; color: #b25e09;">⚠️ Customer Notes / Instructions</h3>
                    {''.join([f'<p><strong>{item.get("product_name", "Product")}:</strong> {item.get("note")}</p>' for item in populated_items if item.get("note")])}
                </div>
                ''' if any(item.get("note") for item in populated_items) else ""}
                
                <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Shipping Address</h3>
                    <p>
                        {order.shipping_address.get('fullName', 'N/A')}<br>
                        {order.shipping_address.get('address', 'N/A')}<br>
                        {order.shipping_address.get('city', 'N/A')}, {order.shipping_address.get('state', 'N/A')} - {order.shipping_address.get('pincode', 'N/A')}<br>
                        Phone: {order.shipping_address.get('phone', 'N/A')}
                    </p>
                </div>
                
                <p style="margin-top: 30px;">
                    <a href="https://ved3dcreations.com/admin/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">View in Admin Dashboard</a>
                </p>
            </div>
        </body>
        </html>
        """
        for admin_email in admin_emails:
            await send_email(admin_email.strip(), f"New Order: {order.id[:8].upper()}", admin_order_html)
    except Exception as e:
        logger.error(f"Failed to send admin order notifications: {str(e)}")

    # Send order confirmation email only for paid or COD orders
    if order.payment_status in ["paid", "Cash on Delivery"]:
        try:
            order_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #8b5cf6;">Order Confirmation 🎉</h2>
                    <p>Hi {current_user['name']},</p>
                    <p>Thank you for your order! We've received your order and will process it shortly.</p>
                    
                    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <h3 style="margin-top: 0;">Order Details</h3>
                        <p><strong>Order ID:</strong> {order.id[:8].upper()}</p>
                        <p><strong>Total Amount:</strong> ₹{order.total_amount:.2f}</p>
                        <p><strong>Payment Method:</strong> {order.payment_method.upper()}</p>
                        <p><strong>Items:</strong> {len(order.items)} item(s)</p>
                    </div>
                    
                    <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <h3 style="margin-top: 0;">Shipping Address</h3>
                        <p>
                            {order.shipping_address['fullName']}<br>
                            {order.shipping_address['address']}<br>
                            {order.shipping_address['city']}, {order.shipping_address['state']} - {order.shipping_address['pincode']}<br>
                            Phone: {order.shipping_address['phone']}
                        </p>
                    </div>
                    
                    <p>We'll send you another email when your order ships.</p>
                    
                    <p style="margin-top: 30px; color: #666; font-size: 14px;">
                        Questions? Contact us:<br>
                        📧 ved3dcreations@gmail.com<br>
                        📞 8553552031 / 9148452031
                    </p>
                </div>
            </body>
            </html>
            """
            await send_email(current_user["email"], f"Order Confirmation - Ved3dCreations #{order.id[:8].upper()}", order_html)
        except Exception as e:
            logger.error(f"Failed to send user order confirmation: {str(e)}")

@router.post("/create-razorpay-order")
async def create_razor_order(amount_data: dict, current_user: dict = Depends(get_current_user)):
    db_settings = await get_db_settings()
    if not db_settings.get("razorpay_enabled", True):
        raise HTTPException(status_code=400, detail="Razorpay is currently disabled")
    
    amount = amount_data.get("amount")
    credits_used = float(amount_data.get("credits_used", 0) or 0)
    if "items" in amount_data and "shipping_address" in amount_data:
        items = [CartItem(**item) if isinstance(item, dict) else item for item in amount_data["items"]]
        calculated_amount = await calculate_order_total(items, amount_data["shipping_address"])
        amount = max(calculated_amount - credits_used, 0)
    elif amount is None:
        raise HTTPException(status_code=400, detail="Amount is required")

    amount_paise = int(amount * 100)
    
    try:
        razor_order = razorpay_client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "payment_capture": 1
        })
        return razor_order
    except Exception as e:
        logger.error(f"Failed to create Razorpay order: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create payment order")

@router.post("")
async def create_order(order_data: OrderCreate, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    calculated_total = await calculate_order_total(order_data.items, order_data.shipping_address)
    
    # Verify credits
    credits_used = order_data.credits_used
    if credits_used > 0:
        available_credits = current_user.get("credits", 0)
        if credits_used > available_credits:
            raise HTTPException(status_code=400, detail="Insufficient credits")
        if credits_used > calculated_total:
            credits_used = calculated_total
        
        # Deduct credits from user immediately
        await db.users.update_one(
            {"id": current_user["id"]},
            {"$inc": {"credits": -credits_used}}
        )
    
    final_total = calculated_total - credits_used
    
    if order_data.payment_method == "cod":
        payment_status = "Cash on Delivery"
    elif order_data.payment_method == "razorpay":
        payment_status = "pending"
    else:
        payment_status = "pending"

    order = Order(
        user_id=current_user["id"],
        items=order_data.items,
        total_amount=final_total,
        shipping_address=order_data.shipping_address,
        payment_method=order_data.payment_method,
        razorpay_payment_id=order_data.razorpay_payment_id,
        razorpay_order_id=order_data.razorpay_order_id,
        payment_status=payment_status,
        credits_used=credits_used
    )
    
    doc = order.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.orders.insert_one(doc)
    await db.carts.delete_one({"user_id": current_user["id"]})
    
    populated_items = []
    for item in order.items:
        item_dict = item.model_dump()
        product = await db.products.find_one({"id": item.product_id}, {"_id": 0, "name": 1})
        if product:
            item_dict["product_name"] = product.get("name")
        populated_items.append(item_dict)

    background_tasks.add_task(send_order_notifications, order, current_user, populated_items)
    return order

@router.put("/{order_id}/payment")
async def update_payment_status(order_id: str, payment_data: dict, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    payment_status = payment_data.get("payment_status")
    if payment_status not in ["pending", "paid", "payment failed", "Cash on Delivery"]:
        raise HTTPException(status_code=400, detail="Invalid payment status")
    
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if payment_status == "paid" and order.get("payment_method") == "razorpay":
        razorpay_payment_id = payment_data.get("razorpay_payment_id")
        razorpay_order_id = payment_data.get("razorpay_order_id")
        razorpay_signature = payment_data.get("razorpay_signature")
        
        if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature]):
            raise HTTPException(status_code=400, detail="Missing Razorpay payment details or signature")
        
        if razorpay_signature:
            try:
                razorpay_client.utility.verify_payment_signature({
                    'razorpay_order_id': razorpay_order_id,
                    'razorpay_payment_id': razorpay_payment_id,
                    'razorpay_signature': razorpay_signature
                })
            except Exception as e:
                logger.error(f"Razorpay signature verification failed for order {order_id}: {str(e)}")
                raise HTTPException(status_code=400, detail="Payment verification failed")

    update_fields = {"payment_status": payment_status}
    for key in ["razorpay_payment_id", "razorpay_order_id", "razorpay_signature"]:
        if key in payment_data:
            update_fields[key] = payment_data[key]
        
    await db.orders.update_one({"id": order_id}, {"$set": update_fields})
    
    # Process referral reward if payment is successful and order is already delivered
    if payment_status in ["paid", "Cash on Delivery"]:
        updated_order = await db.orders.find_one({"id": order_id}, {"_id": 0})
        from ..core.utils import process_referral_reward
        await process_referral_reward(updated_order)
    
    if payment_status == "paid" and order.get("payment_status") != "paid":
        order_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #8b5cf6;">Order Confirmation 🎉</h2>
                <p>Hi {current_user['name']},</p>
                <p>Thank you for your order! We've received your payment and will process your order shortly.</p>
                
                <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Order Details</h3>
                    <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                    <p><strong>Total Amount:</strong> ₹{order['total_amount']:.2f}</p>
                    <p><strong>Payment Method:</strong> {order['payment_method'].upper()}</p>
                    <p><strong>Items:</strong> {len(order['items'])} item(s)</p>
                </div>
                
                <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Shipping Address</h3>
                    <p>
                        {order['shipping_address']['fullName']}<br>
                        {order['shipping_address']['address']}<br>
                        {order['shipping_address']['city']}, {order['shipping_address']['state']} - {order['shipping_address']['pincode']}<br>
                        Phone: {order['shipping_address']['phone']}
                    </p>
                </div>
                
                <p>We'll send you another email when your order ships.</p>
                
                <p style="margin-top: 30px; color: #666; font-size: 14px;">
                    Questions? Contact us:<br>
                    📧 ved3dcreations@gmail.com<br>
                    📞 8553552031 / 9148452031
                </p>
            </div>
        </body>
        </html>
        """
        background_tasks.add_task(send_email, current_user["email"], f"Order Confirmation - Ved3dCreations #{order['id'][:8].upper()}", order_html)
    
    elif payment_status == "payment failed" and order.get("payment_status") == "pending":
        # Refund credits if any were used
        credits_used = order.get("credits_used", 0)
        if credits_used > 0:
            await db.users.update_one(
                {"id": current_user["id"]},
                {"$inc": {"credits": credits_used}}
            )
            logger.info(f"Refunded {credits_used} credits to user {current_user['id']} for failed order {order_id}")

        failure_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #ef4444;">Payment Failed ❌</h2>
                <p>Hi {current_user['name']},</p>
                <p>We noticed that your payment for order #{order['id'][:8].upper()} was not successful or was cancelled.</p>
                
                <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
                    <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                    <p><strong>Amount:</strong> ₹{order['total_amount']:.2f}</p>
                    <p><strong>Reason:</strong> Payment was not completed or failed at the gateway.</p>
                </div>
                
                <p>Don't worry! Your items are still in your cart, or you can try paying again from your orders page.</p>
                
                <p style="margin-top: 30px;">
                    <a href="https://ved3dcreations.com/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Go to My Orders</a>
                </p>
                
                <p style="margin-top: 30px; color: #666; font-size: 14px;">
                    Need help? Contact us:<br>
                    📧 ved3dcreations@gmail.com<br>
                    📞 8553552031 / 9148452031
                </p>
            </div>
        </body>
        </html>
        """
        background_tasks.add_task(send_email, current_user["email"], f"Payment Failed - Ved3dCreations #{order['id'][:8].upper()}", failure_html)
        
    return {"message": "Payment status updated successfully"}

@router.get("")
async def get_user_orders(current_user: dict = Depends(get_current_user)):
    orders = await db.orders.find({"user_id": current_user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    for order in orders:
        if isinstance(order.get("created_at"), str):
            order["created_at"] = datetime.fromisoformat(order["created_at"])
    return orders

@router.get("/{order_id}")
async def get_order_details(order_id: str, current_user: dict = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if isinstance(order.get("created_at"), str):
        order["created_at"] = datetime.fromisoformat(order["created_at"])
        
    # Populate products info
    populated_items = []
    for item in order.get("items", []):
        product = await db.products.find_one({"id": item["product_id"]}, {"_id": 0, "name": 1, "images": 1, "price": 1, "slug": 1})
        if product:
            item.update(product)
        populated_items.append(item)
    
    order["items"] = populated_items
    return order

@router.post("/{order_id}/cancel")
async def cancel_order(order_id: str, current_user: dict = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order["order_status"] not in ["placed", "accepted"]:
        raise HTTPException(status_code=400, detail=f"Order cannot be cancelled in {order['order_status']} state")
    
    await db.orders.update_one({"id": order_id}, {"$set": {"order_status": "cancelled"}})
    
    # Send cancellation email
    try:
        user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0})
        if user and user.get("email"):
            refund_info = ""
            if order.get("payment_method") == "razorpay" and order.get("payment_status") == "paid":
                refund_info = """
                <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
                    <h3 style="margin-top: 0; color: #991b1b;">Refund Information</h3>
                    <p>Since this was an online payment, your refund will be processed within <strong>4-7 business days</strong>.</p>
                </div>
                """
            
            cancel_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #ef4444;">Order Cancelled ❌</h2>
                    <p>Hi {user.get('name', 'Customer')},</p>
                    <p>Your order has been cancelled successfully.</p>
                    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                        <p><strong>Status:</strong> <span style="color: #ef4444; font-weight: bold;">CANCELLED</span></p>
                    </div>
                    {refund_info}
                    <p style="margin-top: 30px; color: #666; font-size: 14px;">Questions? Contact us: ved3dcreations@gmail.com</p>
                </div>
            </body>
            </html>
            """
            await send_email(user["email"], "Order Cancelled - Ved3dCreations", cancel_html)
    except Exception as e:
        logger.error(f"Failed to send cancellation email: {str(e)}")
    
    return {"message": "Order cancelled successfully"}
