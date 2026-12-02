import logging
from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from datetime import datetime, timezone
from ..models.schemas import Cart, CartItem, CartQuantityUpdate, MAX_ITEM_QUANTITY
from ..core.database import db
from ..core.security import get_current_user

router = APIRouter()
logger = logging.getLogger(__name__)

DESIGN_KEY_PREFIX = "design:"


def _same_item(stored: dict, product_id, design_id, color, note) -> bool:
    return (
        (stored.get("product_id") or None) == (product_id or None)
        and (stored.get("design_id") or None) == (design_id or None)
        and (stored.get("color") or None) == (color or None)
        and (stored.get("note") or None) == (note or None)
    )


async def _save_items(user_id: str, items: list):
    await db.carts.update_one(
        {"user_id": user_id},
        {"$set": {"items": items, "updated_at": datetime.now(timezone.utc).isoformat()}},
    )


async def add_item_to_cart(user_id: str, item: dict):
    """Add (or increase) an item in the user's cart. `item` is a validated CartItem dict."""
    cart = await db.carts.find_one({"user_id": user_id}, {"_id": 0})
    if not cart:
        doc = Cart(user_id=user_id, items=[CartItem(**item)]).model_dump()
        doc["updated_at"] = doc["updated_at"].isoformat()
        await db.carts.insert_one(doc)
        return
    items = cart.get("items", [])
    for stored in items:
        if _same_item(stored, item.get("product_id"), item.get("design_id"), item.get("color"), item.get("note")):
            stored["quantity"] = min(int(stored.get("quantity", 0)) + item["quantity"], MAX_ITEM_QUANTITY)
            break
    else:
        items.append(item)
    await _save_items(user_id, items)


@router.post("/add")
@router.post("")
async def add_to_cart(item: CartItem, current_user: dict = Depends(get_current_user)):
    if item.product_id:
        exists = await db.products.find_one({"id": item.product_id}, {"_id": 1})
    else:
        exists = await db.custom_designs.find_one({"id": item.design_id, "user_id": current_user["id"]}, {"_id": 1})
    if not exists:
        raise HTTPException(status_code=404, detail="Product not found")
    try:
        await add_item_to_cart(current_user["id"], item.model_dump())
        return {"message": "Item added to cart"}
    except Exception as e:
        logger.error(f"Error adding to cart: {str(e)}")
        raise HTTPException(status_code=500, detail="Could not add item to cart")


@router.put("/update")
async def update_cart_quantity(item: CartQuantityUpdate, current_user: dict = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")

    items = cart.get("items", [])
    match = next((i for i in items if _same_item(i, item.product_id, item.design_id, item.color, item.note)), None)
    if not match:
        raise HTTPException(status_code=404, detail="Item not found in cart")

    if item.quantity <= 0:
        items = [i for i in items if i is not match]
    else:
        match["quantity"] = item.quantity
    await _save_items(current_user["id"], items)
    return {"message": "Cart updated"}


@router.get("")
async def get_cart(current_user: dict = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    if not cart:
        empty = Cart(user_id=current_user["id"], items=[]).model_dump()
        empty["updated_at"] = empty["updated_at"].isoformat()
        return empty
    if isinstance(cart.get("updated_at"), str):
        try:
            cart["updated_at"] = datetime.fromisoformat(cart["updated_at"])
        except ValueError:
            cart["updated_at"] = datetime.now(timezone.utc)
    return cart


@router.delete("/item/{item_key}")
async def remove_from_cart(item_key: str, color: Optional[str] = None, note: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    """item_key is a product id, or "design:<id>" for a custom letter."""
    product_id, design_id = item_key, None
    if item_key.startswith(DESIGN_KEY_PREFIX):
        product_id, design_id = None, item_key[len(DESIGN_KEY_PREFIX):]
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    if cart:
        items = [i for i in cart.get("items", []) if not _same_item(i, product_id, design_id, color, note)]
        await _save_items(current_user["id"], items)
    return {"message": "Item removed"}
