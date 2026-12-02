import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from ..core.database import db
from ..core.security import get_admin_user, get_current_user
from ..models.schemas import CouponIn, CouponValidateRequest
from ..services import coupons
from .orders import calculate_order_breakdown

router = APIRouter()        # /api/coupons
admin_router = APIRouter()  # /api/admin/coupons


@router.post("/validate")
async def validate_coupon(body: CouponValidateRequest, user: dict = Depends(get_current_user)):
    """Checkout preview of a coupon. The order endpoint re-checks it when the order is placed."""
    breakdown = await calculate_order_breakdown(body.items, {}, user["id"])
    try:
        coupon, discount = await coupons.evaluate(body.code, user["id"], breakdown["subtotal"])
    except coupons.CouponError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"code": coupon["code"], "discount": discount, "description": coupon.get("description") or "",
            "subtotal": breakdown["subtotal"]}


def _validate_expiry(value):
    if value:
        try:
            coupons._parse_expiry(value)
        except ValueError:
            raise HTTPException(status_code=400, detail="Expiry must be a date like 2026-12-31")


@admin_router.get("", dependencies=[Depends(get_admin_user)])
async def list_coupons():
    return await db.coupons.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)


@admin_router.post("", dependencies=[Depends(get_admin_user)])
async def create_coupon(body: CouponIn):
    _validate_expiry(body.expires_at)
    if await db.coupons.find_one({"code": body.code}, {"_id": 1}):
        raise HTTPException(status_code=400, detail="A coupon with this code already exists")
    doc = {**body.model_dump(), "id": str(uuid.uuid4()), "used_count": 0, "created_at": datetime.now(timezone.utc).isoformat()}
    await db.coupons.insert_one(doc)
    doc.pop("_id", None)
    return doc


@admin_router.put("/{coupon_id}", dependencies=[Depends(get_admin_user)])
async def update_coupon(coupon_id: str, body: CouponIn):
    _validate_expiry(body.expires_at)
    clash = await db.coupons.find_one({"code": body.code, "id": {"$ne": coupon_id}}, {"_id": 1})
    if clash:
        raise HTTPException(status_code=400, detail="A coupon with this code already exists")
    result = await db.coupons.update_one({"id": coupon_id}, {"$set": body.model_dump()})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Coupon not found")
    return await db.coupons.find_one({"id": coupon_id}, {"_id": 0})


@admin_router.delete("/{coupon_id}", dependencies=[Depends(get_admin_user)])
async def delete_coupon(coupon_id: str):
    result = await db.coupons.delete_one({"id": coupon_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Coupon not found")
    return {"message": "Coupon deleted"}
