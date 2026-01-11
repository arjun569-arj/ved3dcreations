from fastapi import APIRouter, HTTPException, Depends, status
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from ..models.schemas import StoreSettings, AdminChangePassword
from ..core.database import db
from ..core.security import get_admin_user, verify_password, hash_password
from ..services.email import send_email
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

@router.get("/orders", dependencies=[Depends(get_admin_user)])
async def get_all_orders(status: Optional[str] = None):
    query = {"payment_status": {"$ne": "pending"}}
    if status and status != "all":
        query["order_status"] = status
        
    orders = await db.orders.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    
    for order in orders:
        if isinstance(order.get("created_at"), str):
            order["created_at"] = datetime.fromisoformat(order["created_at"])
            
        populated_items = []
        for item in order.get("items", []):
            product = await db.products.find_one({"id": item["product_id"]}, {"_id": 0})
            if product:
                item["product_name"] = product.get("name")
                item["product_price"] = product.get("price")
                item["product_image"] = product.get("images")[0] if product.get("images") else None
            populated_items.append(item)
        order["items"] = populated_items
        
        user = await db.users.find_one({"id": order.get("user_id")}, {"_id": 0, "email": 1})
        if user:
            order["user_email"] = user.get("email")
        
    return orders

@router.get("/users", dependencies=[Depends(get_admin_user)])
async def get_all_users():
    users = await db.users.find({}, {"_id": 0, "password": 0}).to_list(1000)
    for user in users:
        if isinstance(user.get("created_at"), str):
            user["created_at"] = datetime.fromisoformat(user["created_at"])
    return users

@router.get("/stats", dependencies=[Depends(get_admin_user)])
async def get_admin_stats():
    total_users = await db.users.count_documents({})
    total_orders = await db.orders.count_documents({"order_status": {"$ne": "cancelled"}, "payment_status": {"$in": ["paid", "Cash on Delivery"]}})
    total_products = await db.products.count_documents({})
    
    orders = await db.orders.find(
        {"order_status": {"$ne": "cancelled"}, "payment_status": {"$in": ["paid", "Cash on Delivery"]}}, 
        {"_id": 0, "total_amount": 1}
    ).to_list(1000)
    total_revenue = sum(order.get("total_amount", 0) for order in orders)
    
    return {
        "total_users": total_users,
        "total_orders": total_orders,
        "total_products": total_products,
        "total_revenue": total_revenue
    }

@router.get("/analytics", dependencies=[Depends(get_admin_user)])
async def get_admin_analytics(start_date: Optional[str] = None, end_date: Optional[str] = None):
    try:
        match_query = {}
        if start_date or end_date:
            date_filter = {}
            if start_date: date_filter["$gte"] = start_date
            if end_date: date_filter["$lte"] = end_date
            match_query["created_at"] = date_filter

        # Orders by status
        pipeline = [{"$match": match_query} if match_query else {"$match": {}}, {"$group": {"_id": "$order_status", "count": {"$sum": 1}}}]
        orders_by_status = {item["_id"]: item["count"] async for item in db.orders.aggregate(pipeline)}
        
        # Revenue by status
        pipeline = [{"$match": match_query} if match_query else {"$match": {}}, {"$group": {"_id": "$order_status", "revenue": {"$sum": "$total_amount"}}}]
        revenue_by_status = {item["_id"]: item["revenue"] async for item in db.orders.aggregate(pipeline)}
        
        # Sales trends (last 30 days)
        trend_match = match_query.copy()
        if "created_at" not in trend_match:
            thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
            trend_match["created_at"] = {"$gte": thirty_days_ago.isoformat()}
        trend_match["order_status"] = {"$ne": "cancelled"}
        trend_match["payment_status"] = {"$in": ["paid", "Cash on Delivery"]}
        
        pipeline = [
            {"$match": trend_match},
            {"$project": {"date": {"$substr": ["$created_at", 0, 10]}, "total_amount": 1}},
            {"$group": {"_id": "$date", "daily_revenue": {"$sum": "$total_amount"}, "order_count": {"$sum": 1}}},
            {"$sort": {"_id": 1}}
        ]
        sales_trend = [item async for item in db.orders.aggregate(pipeline)]
        
        # Top Products
        product_match = match_query.copy()
        product_match["order_status"] = {"$ne": "cancelled"}
        product_match["payment_status"] = {"$in": ["paid", "Cash on Delivery"]}
        pipeline = [
            {"$match": product_match},
            {"$unwind": "$items"},
            {"$group": {"_id": "$items.product_id", "count": {"$sum": "$items.quantity"}}},
            {"$sort": {"count": -1}},
            {"$limit": 5}
        ]
        top_products_raw = [item async for item in db.orders.aggregate(pipeline)]
        top_products = []
        for item in top_products_raw:
            product = await db.products.find_one({"id": item["_id"]}, {"_id": 0, "name": 1})
            if product: top_products.append({"name": product["name"], "count": item["count"]})
                
        return {
            "orders_by_status": orders_by_status,
            "revenue_by_status": revenue_by_status,
            "sales_trend": sales_trend,
            "top_products": top_products
        }
    except Exception as e:
        logger.error(f"Analytics error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/settings", dependencies=[Depends(get_admin_user)])
async def get_admin_settings():
    settings = await db.settings.find_one({}, {"_id": 0})
    if not settings:
        return {"razorpay_enabled": True, "announcement_message": "", "announcement_enabled": False}
    return settings

@router.put("/settings", dependencies=[Depends(get_admin_user)])
async def update_settings(settings_data: StoreSettings):
    await db.settings.update_one({}, {"$set": settings_data.model_dump()}, upsert=True)
    return {"message": "Settings updated successfully"}

@router.post("/change-password")
async def change_admin_password(data: AdminChangePassword, current_user: dict = Depends(get_admin_user)):
    user_doc = await db.users.find_one({"id": current_user["id"]})
    if not user_doc or not verify_password(data.current_password, user_doc["password"]):
        raise HTTPException(status_code=400, detail="Incorrect current password")
    
    await db.users.update_one({"id": current_user["id"]}, {"$set": {"password": hash_password(data.new_password)}})
    return {"message": "Password updated successfully"}

@router.delete("/users/{user_id}", dependencies=[Depends(get_admin_user)])
async def delete_user(user_id: str):
    result = await db.users.delete_one({"id": user_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}

@router.put("/orders/{order_id}/status", dependencies=[Depends(get_admin_user)])
async def update_order_status(order_id: str, status_data: dict):
    order_status = status_data.get("order_status")
    if order_status not in ["placed", "accepted", "confirmed", "packed", "shipped", "delivered", "cancelled"]:
        raise HTTPException(status_code=400, detail="Invalid order status")
    
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    update_fields = {"order_status": order_status}
    for field in ["tracking_number", "courier_service", "delivery_timeframe"]:
        if field in status_data: update_fields[field] = status_data[field]
    
    await db.orders.update_one({"id": order_id}, {"$set": update_fields})
    
    # Send status update email
    try:
        user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0})
        if user and user.get("email"):
            status_messages = {
                "placed": "Your order has been placed successfully.",
                "accepted": "Your order has been accepted and is being processed.",
                "confirmed": "Your order has been confirmed and is being processed.",
                "packed": "Your order has been packed and is ready for shipment.",
                "shipped": "Your order has been shipped! It's on its way to you.",
                "delivered": "Your order has been delivered. Enjoy your 3D printed creations!",
                "cancelled": "Your order has been cancelled."
            }
            status_msg = status_messages.get(order_status, f"Your order status has been updated to {order_status}.")
            
            tracking_info = ""
            if "tracking_number" in update_fields and "courier_service" in update_fields:
                tracking_info = f"""
                <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #3b82f6;">
                    <h3 style="margin-top: 0; color: #1e40af;">Tracking Information</h3>
                    <p><strong>Courier:</strong> {update_fields['courier_service']}</p>
                    <p><strong>Tracking Number:</strong> {update_fields['tracking_number']}</p>
                </div>
                """
            
            status_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #8b5cf6;">Order Status Updated</h2>
                    <p>Hi {user.get('name', 'Customer')},</p>
                    <p>{status_msg}</p>
                    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                        <p><strong>New Status:</strong> <span style="text-transform: uppercase; font-weight: bold;">{order_status}</span></p>
                    </div>
                    {tracking_info}
                    <p style="margin-top: 30px; color: #666; font-size: 14px;">Questions? Contact us: ved3dcreations@gmail.com</p>
                </div>
            </body>
            </html>
            """
            await send_email(user["email"], f"Order Update: {order['id'][:8].upper()}", status_html)
    except Exception as e:
        logger.error(f"Failed to send status update email: {str(e)}")
    
    return {"message": "Order status updated successfully"}

@router.get("/subscriptions", dependencies=[Depends(get_admin_user)])
async def get_subscriptions():
    subscriptions = await db.subscriptions.find({}, {"_id": 0}).sort("subscribed_at", -1).to_list(1000)
    for sub in subscriptions:
        if isinstance(sub.get("subscribed_at"), str):
            sub["subscribed_at"] = datetime.fromisoformat(sub["subscribed_at"])
    return subscriptions
