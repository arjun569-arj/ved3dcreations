import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends, status, BackgroundTasks
from ..models.schemas import UserRegister, UserLogin, User, PasswordResetToken
from ..core.security import hash_password, verify_password, create_token, get_current_user
from ..core.database import db
from ..services.email import send_email
import os

router = APIRouter()

@router.post("/register")
async def register(user_data: UserRegister, background_tasks: BackgroundTasks):
    email_lower = user_data.email.lower()
    existing = await db.users.find_one({"email": email_lower})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user = User(
        email=email_lower,
        name=user_data.name,
        is_admin=False
    )
    
    # Handle referral
    if user_data.referral_code:
        settings = await db.settings.find_one({}, {"referral_enabled": 1})
        referral_enabled = True if not settings else settings.get("referral_enabled", True)
        if referral_enabled:
            referrer = await db.users.find_one({"referral_code": user_data.referral_code.upper()})
            if referrer:
                user.referred_by = referrer["id"]
                
                # Mark the referral as registered if it exists
                await db.referrals.update_one(
                    {"referrer_id": referrer["id"], "referred_email": email_lower, "status": "pending"},
                    {"$set": {"status": "registered"}}
                )

    doc = user.model_dump()
    doc["password"] = hash_password(user_data.password)
    doc["created_at"] = doc["created_at"].isoformat()
    
    await db.users.insert_one(doc)
    
    # Send welcome email
    welcome_html = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #8b5cf6;">Welcome to Ved3dCreations! 🎉</h2>
            <p>Hi {user_data.name},</p>
            <p>Thank you for registering with Ved3dCreations! We're excited to have you as part of our community.</p>
            <p>Explore our unique collection of 3D printed products and bring your imagination to life.</p>
            <p style="margin-top: 30px;">
                <a href="https://ved3dcreations.com/products" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Browse Products</a>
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
    background_tasks.add_task(send_email, user_data.email, "Welcome to Ved3dCreations!", welcome_html)
    
    token = create_token(user.id, user.email, user.is_admin)
    return {"token": token, "user": user.model_dump()}

@router.post("/login")
async def login(credentials: UserLogin):
    email_lower = credentials.email.lower()
    user_doc = await db.users.find_one({"email": email_lower}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not verify_password(credentials.password, user_doc["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    del user_doc["password"]
    token = create_token(user_doc["id"], user_doc["email"], user_doc.get("is_admin", False))
    return {"token": token, "user": user_doc}

@router.get("/me")
@router.get("/profile")
async def get_me(current_user: dict = Depends(get_current_user)):
    return current_user

@router.put("/profile")
async def update_profile(profile_data: dict, current_user: dict = Depends(get_current_user)):
    allowed_fields = ["name", "phone", "email", "address", "photo_url"]
    update_data = {k: v for k, v in profile_data.items() if k in allowed_fields}
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    
    if "email" in update_data and update_data["email"] != current_user["email"]:
        existing = await db.users.find_one({"email": update_data["email"]}, {"_id": 0})
        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")
    
    result = await db.users.update_one({"id": current_user["id"]}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    
    updated_user = await db.users.find_one({"id": current_user["id"]}, {"_id": 0, "password": 0})
    return updated_user

@router.post("/forgot-password")
async def forgot_password(email_data: dict, background_tasks: BackgroundTasks):
    email = email_data.get("email")
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    
    user = await db.users.find_one({"email": email}, {"_id": 0})
    if not user:
        return {"message": "If the email exists, a password reset link has been sent"}
    
    reset_token = PasswordResetToken(user_id=user["id"])
    doc = reset_token.model_dump()
    doc["expires_at"] = doc["expires_at"].isoformat()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.password_reset_tokens.insert_one(doc)
    
    frontend_url = os.environ.get('FRONTEND_URL', 'https://ved3dcreations.com')
    reset_link = f"{frontend_url}/reset-password?token={reset_token.token}"
    
    reset_html = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #8b5cf6;">Password Reset Request</h2>
            <p>Hi {user['name']},</p>
            <p>We received a request to reset your password for your Ved3dCreations account.</p>
            <p>Click the button below to reset your password:</p>
            <p style="margin: 30px 0;">
                <a href="{reset_link}" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px; display: inline-block;">Reset Password</a>
            </p>
            <p style="color: #666; font-size: 14px;">This link will expire in 1 hour.</p>
            <p style="margin-top: 30px; color: #666; font-size: 14px;">Questions? Contact us: ved3dcreations@gmail.com</p>
        </div>
    </body>
    </html>
    """
    background_tasks.add_task(send_email, email, "Reset Your Password - Ved3dCreations", reset_html)
    return {"message": "If the email exists, a password reset link has been sent"}

@router.post("/verify-reset-token")
async def verify_reset_token(token_data: dict):
    token = token_data.get("token")
    if not token:
        raise HTTPException(status_code=400, detail="Token is required")
    
    reset_token_doc = await db.password_reset_tokens.find_one({"token": token}, {"_id": 0})
    if not reset_token_doc or reset_token_doc.get("used"):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    
    expires_at = reset_token_doc["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset link has expired")
    
    return {"valid": True}

@router.post("/reset-password")
async def reset_password(reset_data: dict):
    token = reset_data.get("token")
    new_password = reset_data.get("password")
    
    if not token or not new_password:
        raise HTTPException(status_code=400, detail="Token and password are required")
    if len(new_password) < 8 or len(new_password) > 128:
        raise HTTPException(status_code=400, detail="Password must be 8-128 characters")
    if not any(ch.isalpha() for ch in new_password) or not any(ch.isdigit() for ch in new_password):
        raise HTTPException(status_code=400, detail="Password must contain letters and numbers")
    
    reset_token_doc = await db.password_reset_tokens.find_one({"token": token}, {"_id": 0})
    if not reset_token_doc or reset_token_doc.get("used"):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    
    expires_at = reset_token_doc["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset link has expired")
    
    hashed_password = hash_password(new_password)
    await db.users.update_one({"id": reset_token_doc["user_id"]}, {"$set": {"password": hashed_password}})
    await db.password_reset_tokens.update_one({"token": token}, {"$set": {"used": True}})
    
    return {"message": "Password reset successfully"}

@router.get("/referrer/{code}")
async def get_referrer_name(code: str):
    settings = await db.settings.find_one({}, {"referral_enabled": 1})
    if settings and not settings.get("referral_enabled", True):
        raise HTTPException(status_code=400, detail="Referral program is disabled")

    user = await db.users.find_one({"referral_code": code.upper()}, {"_id": 0, "name": 1})
    if not user:
        raise HTTPException(status_code=404, detail="Invalid referral code")
    return {"name": user["name"]}
