import asyncio
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Response
from typing import List, Optional
from datetime import datetime, timezone
import uuid
import os
from pathlib import Path
import cloudinary
import cloudinary.uploader
from ..models.schemas import HeroImage, HeroImageCreate, ContactMessage, EmailSubscription, SubscribeRequest
from ..core.database import db
from ..core.security import get_admin_user
from ..core.config import settings
from ..services.email import send_email, esc
from ..core.tasks import build_sitemap_xml, build_merchant_feed_xml

router = APIRouter()

@router.get("/settings")
async def get_public_settings():
    db_settings = await db.settings.find_one({}, {"_id": 0})
    if not db_settings:
        db_settings = {
            "razorpay_enabled": True,
            "announcement_message": "",
            "announcement_enabled": False,
            "referral_enabled": True
        }
    if "referral_enabled" not in db_settings:
        db_settings["referral_enabled"] = True
    db_settings["razorpay_key_id"] = settings.RAZORPAY_KEY_ID
    return db_settings

@router.get("/hero-images", response_model=List[HeroImage])
async def get_hero_images():
    images = await db.hero_images.find({}, {"_id": 0}).sort("order", 1).to_list(100)
    for img in images:
        if isinstance(img.get("created_at"), str):
            img["created_at"] = datetime.fromisoformat(img["created_at"])
    return images

@router.post("/hero-images", dependencies=[Depends(get_admin_user)])
async def create_hero_image(image_data: HeroImageCreate):
    image = HeroImage(**image_data.model_dump())
    doc = image.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.hero_images.insert_one(doc)
    return image

@router.put("/hero-images/{image_id}", dependencies=[Depends(get_admin_user)])
async def update_hero_image(image_id: str, image_data: HeroImageCreate):
    update_data = image_data.model_dump(exclude_unset=True)
    result = await db.hero_images.update_one({"id": image_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Hero image not found")
    return {"message": "Hero image updated"}

@router.delete("/hero-images/{image_id}", dependencies=[Depends(get_admin_user)])
async def delete_hero_image(image_id: str):
    result = await db.hero_images.delete_one({"id": image_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Hero image not found")
    return {"message": "Hero image deleted"}

@router.post("/upload", dependencies=[Depends(get_admin_user)])
async def upload_file(file: UploadFile = File(...)):
    allowed_types = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    ext = Path(file.filename or "").suffix.lower()
    allowed_ext = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

    if file.content_type not in allowed_types or ext not in allowed_ext:
        raise HTTPException(status_code=400, detail="Only image uploads are allowed")

    # Enforce max upload size (10 MB) to prevent abuse.
    file.file.seek(0, 2)
    size_bytes = file.file.tell()
    file.file.seek(0)
    if size_bytes > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large (max 10 MB)")

    try:
        result = await asyncio.to_thread(cloudinary.uploader.upload, file.file)
        return {"url": result.get("secure_url")}
    except Exception:
        raise HTTPException(status_code=500, detail="Upload failed")

@router.post("/subscribe")
async def subscribe(sub_data: SubscribeRequest):
    email = sub_data.email.lower()
    
    existing = await db.subscriptions.find_one({"email": email})
    if existing:
        return {"message": "Already subscribed"}
    
    subscription = EmailSubscription(email=email)
    doc = subscription.model_dump()
    doc["subscribed_at"] = doc["subscribed_at"].isoformat()
    await db.subscriptions.insert_one(doc)
    return {"message": "Subscribed successfully"}

@router.get("/unsubscribe")
async def unsubscribe(email: str):
    # Kept link-only (no login) so unsubscribe links in past emails keep working.
    await db.subscriptions.delete_one({"email": email.strip().lower()[:254]})
    return {"message": "Unsubscribed successfully"}

@router.post("/contact")
async def contact(message: ContactMessage):
    # Send email to admin
    admin_email = os.environ.get('ADMIN_EMAILS', 'ved3dcreations@gmail.com').split(',')[0].strip()
    contact_html = f"""
    <html>
    <body>
        <h2>New Contact Message</h2>
        <p><strong>Name:</strong> {esc(message.name)}</p>
        <p><strong>Email:</strong> {esc(message.email)}</p>
        <p><strong>Subject:</strong> {esc(message.subject)}</p>
        <p><strong>Message:</strong></p>
        <p style="white-space: pre-wrap;">{esc(message.message)}</p>
    </body>
    </html>
    """
    await send_email(admin_email, f"Contact: {message.subject}", contact_html)
    return {"message": "Message sent successfully"}


@router.get("/sitemap.xml")
async def sitemap():
    """Live sitemap; the Vercel site proxies /sitemap.xml here."""
    xml = await build_sitemap_xml()
    return Response(content=xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/feeds/google-merchant.xml")
async def google_merchant_feed():
    """Product feed for Google Merchant Center (free listings in Google Shopping)."""
    xml = await build_merchant_feed_xml()
    return Response(content=xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})
