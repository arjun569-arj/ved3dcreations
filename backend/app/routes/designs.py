import logging
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..core.config import settings
from ..core.database import db
from ..core.security import get_admin_user, get_user_from_bearer_or_cookie
from ..services.designs import (
    DesignError, PNG_MAGIC, PREVIEW_MAX_BYTES, design_as_product, design_label,
    measure_package, save_files, storage_dir, validate_design_json,
)
from .cart import add_item_to_cart

logger = logging.getLogger(__name__)
router = APIRouter()        # mounted at /api/designs
admin_router = APIRouter()  # mounted at /api/admin/designs


async def _read_limited(upload: UploadFile, limit: int, what: str) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The {what} is too large.")
    return data


async def _get_design(design_id: str) -> dict:
    design = await db.custom_designs.find_one({"id": design_id}, {"_id": 0})
    if not design:
        raise HTTPException(status_code=404, detail="Design not found")
    return design


@router.get("/me")
async def who_am_i(user: dict = Depends(get_user_from_bearer_or_cookie)):
    """Used by the letter tool to decide what to show (admins also get file downloads)."""
    return {
        "name": user.get("name"),
        "email": user.get("email"),
        "is_admin": bool(user.get("is_admin")),
        "pricing": {
            "per_gram": settings.LETTER_PRICE_PER_GRAM,
            "fill_factor": settings.LETTER_FILL_FACTOR,
            "density": settings.PLA_DENSITY_G_PER_CM3,
        },
    }


@router.post("")
async def create_design(
    package: UploadFile = File(...),
    design: UploadFile = File(...),
    preview: UploadFile = File(None),
    add_to_cart: bool = Form(True),
    quantity: int = Form(1),
    note: str = Form(""),
    user: dict = Depends(get_user_from_bearer_or_cookie),
):
    if not 1 <= quantity <= 10:
        raise HTTPException(status_code=400, detail="Quantity must be between 1 and 10")
    note = " ".join(note.split())[:300] or None  # gift message / instructions for the workshop
    max_bytes = settings.MAX_DESIGN_UPLOAD_MB * 1024 * 1024
    package_bytes = await _read_limited(package, max_bytes, "design package")
    design_bytes = await _read_limited(design, 2 * 1024 * 1024, "design file")
    preview_bytes = await _read_limited(preview, PREVIEW_MAX_BYTES, "preview picture") if preview else b""
    if preview_bytes and not preview_bytes.startswith(PNG_MAGIC):
        preview_bytes = b""  # not a PNG: just skip the picture

    try:
        design_data = validate_design_json(design_bytes)
        measured = measure_package(package_bytes)
    except DesignError as e:
        raise HTTPException(status_code=400, detail=str(e))

    design_id = str(uuid.uuid4())
    save_files(design_id, package_bytes, design_bytes, preview_bytes)
    doc = {
        "id": design_id,
        "user_id": user["id"],
        "kind": "letter",
        "label": design_label(design_data),
        "grams": measured["grams"],
        "solid_grams": measured["solid_grams"],
        "price": measured["price"],
        "parts": measured["parts"],
        "price_per_gram": settings.LETTER_PRICE_PER_GRAM,
        "has_preview": bool(preview_bytes),
        "status": "draft",
        "order_ids": [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.custom_designs.insert_one(doc)
    doc.pop("_id", None)
    logger.info(f"Design {design_id} saved for user {user['id']}: {measured['grams']} g, ₹{measured['price']}")

    if add_to_cart:
        await add_item_to_cart(user["id"], {"product_id": None, "design_id": design_id, "quantity": quantity, "color": None, "note": note})
    return {**design_as_product(doc), "added_to_cart": add_to_cart, "quantity": quantity, "note": note}


@router.get("/{design_id}")
async def get_design_summary(design_id: str):
    """Public summary (unguessable id) so cart/checkout can show the item."""
    return design_as_product(await _get_design(design_id))


@router.get("/{design_id}/preview")
async def get_design_preview(design_id: str):
    try:
        path = storage_dir(design_id) / "preview.png"
    except DesignError:
        raise HTTPException(status_code=404, detail="Not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


def _download_name(design: dict, suffix: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", design["label"]).strip("_") or "letter"
    return f"{stem}-{design['id'][:8]}{suffix}"


@admin_router.get("/{design_id}/package", dependencies=[Depends(get_admin_user)])
async def download_print_package(design_id: str):
    design = await _get_design(design_id)
    path = storage_dir(design_id) / "package.zip"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Print files are missing on the server")
    return FileResponse(path, media_type="application/zip", filename=_download_name(design, "-print-files.zip"))


@admin_router.get("/{design_id}/design", dependencies=[Depends(get_admin_user)])
async def download_design_file(design_id: str):
    design = await _get_design(design_id)
    path = storage_dir(design_id) / "design.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Design file is missing on the server")
    return FileResponse(path, media_type="application/json", filename=_download_name(design, "-design.json"))
