import logging
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from datetime import datetime, timezone
from ..models.schemas import Cart, CartItem, CartQuantityUpdate, MAX_ITEM_QUANTITY
from ..core.database import db
from ..core.security import get_current_user

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/add")
@router.post("")
async def add_to_cart(item: CartItem, current_user: dict = Depends(get_current_user)):
    product = await db.products.find_one({"id": item.product_id}, {"_id": 1})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    try:
        cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
        
        if not cart:
            logger.info("No existing cart found, creating new one")
            cart_obj = Cart(user_id=current_user["id"], items=[item])
            cart_doc = cart_obj.model_dump()
            if isinstance(cart_doc.get("updated_at"), datetime):
                cart_doc["updated_at"] = cart_doc["updated_at"].isoformat()
            await db.carts.insert_one(cart_doc)
        else:
            logger.info("Existing cart found, updating items")
            items = cart.get("items", [])
            found = False
            for i in items:
                if i["product_id"] == item.product_id and (i.get("color") or None) == (item.color or None) and (i.get("note") or None) == (item.note or None):
                    i["quantity"] = min(int(i.get("quantity", 0)) + item.quantity, MAX_ITEM_QUANTITY)
                    found = True
                    break
            
            if not found:
                items.append(item.model_dump())
            
            await db.carts.update_one(
                {"user_id": current_user["id"]},
                {"$set": {"items": items, "updated_at": datetime.now(timezone.utc).isoformat()}}
            )
        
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
    found = False
    for i in items:
        if i["product_id"] == item.product_id and (i.get("color") or None) == (item.color or None) and (i.get("note") or None) == (item.note or None):
            i["quantity"] = item.quantity
            found = True
            break
    
    if not found:
        raise HTTPException(status_code=404, detail="Item not found in cart")
    
    # Remove item if quantity is 0 or less
    if item.quantity <= 0:
        items = [i for i in items if not (i["product_id"] == item.product_id and (i.get("color") or None) == (item.color or None) and (i.get("note") or None) == (item.note or None))]

    await db.carts.update_one(
        {"user_id": current_user["id"]},
        {"$set": {"items": items, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"message": "Cart updated"}

@router.get("")
async def get_cart(current_user: dict = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    if not cart:
        # Return a consistent empty cart object that matches the Cart schema
        empty_cart = Cart(user_id=current_user["id"], items=[])
        doc = empty_cart.model_dump()
        doc["updated_at"] = doc["updated_at"].isoformat()
        return doc
    
    # Handle both datetime objects and ISO strings for consistency
    if isinstance(cart.get("updated_at"), str):
        try:
            # We want to return it as ISO string for the frontend if that's what it expects, 
            # or let Pydantic handle it. The Cart schema expects a datetime object.
            # FastAPI's JSONResponse will automatically serialize datetime to ISO string.
            cart["updated_at"] = datetime.fromisoformat(cart["updated_at"])
        except ValueError:
            cart["updated_at"] = datetime.now(timezone.utc)
            
    return cart

@router.delete("/item/{product_id}")
async def remove_from_cart(product_id: str, color: Optional[str] = None, note: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    if cart:
        items = [i for i in cart.get("items", []) if not (
            i["product_id"] == product_id and 
            (i.get("color") or None) == (color or None) and 
            (i.get("note") or None) == (note or None)
        )]
        await db.carts.update_one(
            {"user_id": current_user["id"]},
            {"$set": {"items": items, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
    return {"message": "Item removed"}
