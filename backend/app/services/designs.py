"""Custom letter designs made in the letter creation tool.

The browser uploads the full print package (the same zip the tool's "Everything"
download makes: 3MF files, one STL per object and the licence log), the design file
(so the admin can reopen it in the tool) and a preview picture. The server measures
the STLs itself to work out the weight and price, so the price can't be tampered with.
Files are kept privately on disk; only admins can download the print package.
"""
import io
import json
import re
import struct
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List

from ..core.config import settings
from ..core.database import db
from ..core.utils import money

STL_NAME = re.compile(r"^stl/[^/]+\.stl$", re.IGNORECASE)
MAX_UNCOMPRESSED_BYTES = 400 * 1024 * 1024
PREVIEW_MAX_BYTES = 5 * 1024 * 1024
DESIGN_JSON_MAX_BYTES = 2 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class DesignError(ValueError):
    """Invalid upload; the message is safe to show to the customer."""


# --- Geometry -------------------------------------------------------------------

def _signed_volume(ax, ay, az, bx, by, bz, cx, cy, cz) -> float:
    return ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)


def stl_volume_mm3(data: bytes) -> float:
    """Enclosed volume of an STL mesh in mm³ (same formula the tool uses)."""
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if 84 + count * 50 == len(data):
            total = 0.0
            for rec in struct.iter_unpack("<12fH", memoryview(data)[84:]):
                total += _signed_volume(*rec[3:12])
            return abs(total) / 6.0
    # ASCII STL
    text = data.decode("ascii", errors="ignore")
    if "facet" not in text:
        raise DesignError("The design package contains an unreadable STL file.")
    try:
        nums = [float(x) for triple in re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text) for x in triple]
    except ValueError:
        raise DesignError("The design package contains an unreadable STL file.")
    if len(nums) % 9:
        raise DesignError("The design package contains an unreadable STL file.")
    total = 0.0
    for i in range(0, len(nums), 9):
        total += _signed_volume(*nums[i:i + 9])
    return abs(total) / 6.0


def price_for_solid_volume(volume_mm3: float) -> Dict[str, float]:
    solid_grams = volume_mm3 / 1000.0 * settings.PLA_DENSITY_G_PER_CM3
    grams = solid_grams * settings.LETTER_FILL_FACTOR
    return {
        "solid_grams": round(solid_grams, 1),
        "grams": round(grams, 1),
        "price": max(money(grams * settings.LETTER_PRICE_PER_GRAM), 1.0),
    }


def measure_package(package: bytes) -> Dict[str, float]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(package))
    except zipfile.BadZipFile:
        raise DesignError("The design package is not a valid zip file.")
    entries = [i for i in archive.infolist() if STL_NAME.match(i.filename)]
    if not entries:
        raise DesignError("The design package has no STL files. Type a letter first.")
    if sum(i.file_size for i in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
        raise DesignError("The design is too large.")
    volume = sum(stl_volume_mm3(archive.read(i)) for i in entries)
    if volume <= 0:
        raise DesignError("The design is empty.")
    return {**price_for_solid_volume(volume), "parts": len(entries)}


# --- Storage ----------------------------------------------------------------------

def storage_dir(design_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", design_id):
        raise DesignError("Invalid design id.")
    return Path(settings.DESIGN_STORAGE_DIR) / design_id


def save_files(design_id: str, package: bytes, design_json: bytes, preview: bytes):
    folder = storage_dir(design_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "package.zip").write_bytes(package)
    (folder / "design.json").write_bytes(design_json)
    if preview:
        (folder / "preview.png").write_bytes(preview)


def validate_design_json(raw: bytes) -> dict:
    if len(raw) > DESIGN_JSON_MAX_BYTES:
        raise DesignError("The design file is too large.")
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise DesignError("The design file is not valid.")
    if not isinstance(data, dict) or not isinstance(data.get("S"), dict):
        raise DesignError("The design file is not valid.")
    return data


def design_label(design_data: dict) -> str:
    s = design_data.get("S", {})
    letter = str(s.get("letter") or "").strip()[:4]
    name = str(s.get("name") or "").strip()[:40]
    return " · ".join(p for p in (letter, name) if p) or "Custom letter"


# --- Cart / order display -----------------------------------------------------------

def preview_url(design_id: str) -> str:
    return f"{settings.PUBLIC_API_URL}/api/designs/{design_id}/preview"


def design_as_product(design: dict) -> dict:
    """Product-shaped summary so cart and checkout can show a design like a product."""
    return {
        "id": design["id"],
        "design_id": design["id"],
        "is_design": True,
        "name": f"Custom letter: {design['label']}",
        "price": design["price"],
        "grams": design["grams"],
        "images": [preview_url(design["id"])] if design.get("has_preview") else [],
        "description": f"Custom 3D printed letter, about {design['grams']:.0f} g of filament.",
    }


async def describe_items(items: List[dict], with_slug: bool = False) -> List[dict]:
    """Attach product_name / product_price / product_image to order items (products and designs)."""
    product_ids = list({i["product_id"] for i in items if i.get("product_id")})
    design_ids = list({i["design_id"] for i in items if i.get("design_id")})
    products = {}
    if product_ids:
        async for p in db.products.find({"id": {"$in": product_ids}}, {"_id": 0, "id": 1, "name": 1, "price": 1, "images": 1, "slug": 1}):
            products[p["id"]] = p
    designs = {}
    if design_ids:
        async for d in db.custom_designs.find({"id": {"$in": design_ids}}, {"_id": 0}):
            designs[d["id"]] = d
    for item in items:
        if item.get("design_id"):
            d = designs.get(item["design_id"])
            item["is_design"] = True
            if d:
                summary = design_as_product(d)
                item["product_name"] = summary["name"]
                item["product_price"] = d["price"]
                item["product_image"] = summary["images"][0] if summary["images"] else None
                item["design_grams"] = d["grams"]
        else:
            p = products.get(item.get("product_id"))
            if p:
                item["product_name"] = p.get("name")
                item["product_price"] = p.get("price")
                item["product_image"] = (p.get("images") or [None])[0]
                if with_slug:
                    item["product_slug"] = p.get("slug")
    return items


async def design_prices_for_user(design_ids: Iterable[str], user_id: str) -> Dict[str, float]:
    ids = list(set(design_ids))
    if not ids:
        return {}
    prices = {}
    async for d in db.custom_designs.find({"id": {"$in": ids}, "user_id": user_id}, {"_id": 0, "id": 1, "price": 1}):
        prices[d["id"]] = float(d["price"])
    return prices
