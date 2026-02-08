from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from ..models.schemas import Referral, EncashmentRequest
from ..core.security import get_current_user
from ..core.database import db
from ..services.email import send_email
from datetime import datetime, timezone
import os
import uuid

router = APIRouter()

async def get_store_settings():
    settings = await db.settings.find_one({}, {"_id": 0})
    if not settings:
        return {"referral_enabled": True}
    return settings

@router.post("/send")
async def send_referral(data: dict, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    settings = await get_store_settings()
    if not settings.get("referral_enabled", True):
        raise HTTPException(status_code=400, detail="Referral program is currently disabled")

    email = data.get("email")
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    
    # Check if already referred or already a user
    existing_user = await db.users.find_one({"email": email.lower()})
    if existing_user:
        raise HTTPException(status_code=400, detail="This person is already a user")
    
    existing_referral = await db.referrals.find_one({"referred_email": email.lower()})
    if existing_referral:
        raise HTTPException(status_code=400, detail="This email has already been referred")
    
    referral = Referral(
        referrer_id=current_user["id"],
        referred_email=email.lower()
    )
    
    doc = referral.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.referrals.insert_one(doc)
    
    # Send referral email
    frontend_url = os.environ.get('FRONTEND_URL', 'https://ved3dcreations.com')
    
    referral_code = current_user.get('referral_code')
    if not referral_code:
        referral_code = str(uuid.uuid4())[:8].upper()
        await db.users.update_one({"id": current_user["id"]}, {"$set": {"referral_code": referral_code}})
    
    referral_link = f"{frontend_url}/login?ref={referral_code}"
    
    referral_html = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;">
            <h2 style="color: #8b5cf6; text-align: center;">You've Been Invited! 🎁</h2>
            <p>Hi there,</p>
            <p><strong>{current_user['name']}</strong> has invited you to join <strong>Ved3dCreations</strong>!</p>
            <p>Join us to explore amazing 3D printed products. Use the link below to register and start your journey.</p>
            <div style="text-align: center; margin: 30px 0;">
                <a href="{referral_link}" style="background-color: #8b5cf6; color: white; padding: 14px 28px; text-decoration: none; border-radius: 25px; font-weight: bold; display: inline-block;">Join Ved3dCreations</a>
            </div>
            <p style="font-size: 14px; color: #666;">Or use this referral code during registration: <strong>{referral_code}</strong></p>
            <hr style="border: 0; border-top: 1px solid #e2e8f0; margin: 20px 0;">
            <p style="color: #666; font-size: 12px; text-align: center;">
                Ved3dCreations - Bringing Imagination to Life<br>
                📧 ved3dcreations@gmail.com
            </p>
        </div>
    </body>
    </html>
    """
    background_tasks.add_task(send_email, email, f"{current_user['name']} invited you to Ved3dCreations!", referral_html)
    
    return {"message": "Referral sent successfully"}

@router.get("/status")
async def get_referral_status(current_user: dict = Depends(get_current_user)):
    referrals = await db.referrals.find({"referrer_id": current_user["id"]}).to_list(100)
    
    # Also find users who registered with this user's referral code but might not have been in referrals table (manual entry)
    referred_users = await db.users.find({"referred_by": current_user["id"]}, {"name": 1, "email": 1, "created_at": 1}).to_list(100)
    
    # Merge information
    status_list = []
    
    # Start with explicit referrals
    for ref in referrals:
        user_info = next((u for u in referred_users if u["email"] == ref["referred_email"]), None)
        status_list.append({
            "email": ref["referred_email"],
            "status": ref["status"],
            "created_at": ref["created_at"],
            "name": user_info["name"] if user_info else None
        })
    
    # Add users who used the code but weren't in the referrals table
    referred_emails = [r["referred_email"] for r in referrals]
    for user in referred_users:
        if user["email"] not in referred_emails:
            status_list.append({
                "email": user["email"],
                "status": "registered",
                "created_at": user["created_at"],
                "name": user["name"]
            })
            
    return status_list

@router.post("/encash")
async def request_encashment(background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    settings = await get_store_settings()
    if not settings.get("referral_enabled", True):
        raise HTTPException(status_code=400, detail="Referral program is currently disabled")

    credits = current_user.get("credits", 0)
    if credits < 1000:
        raise HTTPException(status_code=400, detail="Minimum 1000 credits required for encashment")
    
    existing_request = await db.encashment_requests.find_one({
        "user_id": current_user["id"],
        "status": "pending"
    })
    if existing_request:
        raise HTTPException(status_code=400, detail="You already have a pending encashment request")
    
    # Deduct credits immediately and lock them
    await db.users.update_one(
        {"id": current_user["id"]},
        {"$inc": {"credits": -float(credits)}}
    )
    
    request = EncashmentRequest(
        user_id=current_user["id"],
        user_name=current_user["name"],
        user_email=current_user["email"],
        amount=float(credits)
    )
    
    doc = request.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.encashment_requests.insert_one(doc)
    
    admin_emails = os.environ.get("ADMIN_EMAILS", "ved3dcreations@gmail.com,arjun569@gmail.com").split(",")
    admin_html = f"""
    <html>
    <body>
        <h2 style="color: #8b5cf6;">New Encashment Request</h2>
        <p><strong>User:</strong> {current_user['name']} ({current_user['email']})</p>
        <p><strong>Amount:</strong> {credits} credits</p>
        <p><strong>Date:</strong> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC</p>
        <p>Please review this request in the admin dashboard.</p>
    </body>
    </html>
    """
    for admin_email in admin_emails:
        background_tasks.add_task(send_email, admin_email.strip(), "New Encashment Request - Ved3dCreations", admin_html)
    
    return {"message": "Encashment request submitted successfully"}

@router.get("/credits")
async def get_credits(current_user: dict = Depends(get_current_user)):
    return {"credits": current_user.get("credits", 0)}
