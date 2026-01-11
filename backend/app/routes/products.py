from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, status
from typing import List, Optional
import re
from datetime import datetime
from ..models.schemas import Product, ProductCreate, Category, CategoryCreate, CategoryUpdate, Review, ReviewCreate
from ..core.database import db
from ..core.security import get_admin_user, get_current_user
from ..core.utils import generate_slug, attach_ratings_to_products
from ..services.email import send_email
import asyncio
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

# --- Categories ---

@router.post("/categories", dependencies=[Depends(get_admin_user)])
async def create_category(category_data: CategoryCreate):
    category = Category(
        name=category_data.name,
        description=category_data.description,
        image=category_data.image,
        slug=category_data.name.lower().replace(" ", "-")
    )
    
    doc = category.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    
    await db.categories.insert_one(doc)
    # await generate_sitemap() # Will implement later
    return category

@router.get("/categories", response_model=List[Category])
async def get_categories():
    categories = await db.categories.find({}, {"_id": 0}).to_list(100)
    for cat in categories:
        if isinstance(cat.get("created_at"), str):
            cat["created_at"] = datetime.fromisoformat(cat["created_at"])
    return categories

@router.patch("/categories/{category_id}", dependencies=[Depends(get_admin_user)])
async def update_category(category_id: str, category_data: CategoryUpdate):
    update_data = {k: v for k, v in category_data.model_dump().items() if v is not None}
    
    if "name" in update_data:
        update_data["slug"] = update_data["name"].lower().replace(" ", "-")
        
    result = await db.categories.update_one({"id": category_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    
    updated_category = await db.categories.find_one({"id": category_id}, {"_id": 0})
    if isinstance(updated_category.get("created_at"), str):
        updated_category["created_at"] = datetime.fromisoformat(updated_category["created_at"])
    return updated_category

@router.delete("/categories/{category_id}", dependencies=[Depends(get_admin_user)])
async def delete_category(category_id: str):
    product_count = await db.products.count_documents({"category_id": category_id})
    if product_count > 0:
        raise HTTPException(status_code=400, detail="Cannot delete category with associated products")
        
    result = await db.categories.delete_one({"id": category_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    return {"message": "Category deleted successfully"}

# --- Products ---

async def notify_subscribers(product: Product):
    try:
        subscribers = await db.subscriptions.find({}, {"_id": 0, "email": 1}).to_list(1000)
        for sub in subscribers:
            email = sub["email"]
            product_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #8b5cf6;">New Product Alert! 🚀</h2>
                    <p>Hi there,</p>
                    <p>We're excited to announce a new addition to our collection: <strong>{product.name}</strong>!</p>
                    
                    <div style="margin: 20px 0;">
                        {"<img src='" + product.images[0] + "' style='max-width: 100%; border-radius: 10px;' />" if product.images else ""}
                        <p>{product.description[:200]}...</p>
                        <p style="font-size: 20px; color: #8b5cf6; font-weight: bold;">Price: ₹{product.price:.2f}</p>
                    </div>

                    <p style="margin-top: 30px;">
                        <a href="https://ved3dcreations.com/products/{product.id}" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">View Product</a>
                    </p>
                    
                    <p style="margin-top: 50px; color: #666; font-size: 12px; border-top: 1px solid #eee; padding-top: 20px;">
                        You are receiving this email because you subscribed to updates from Ved3dCreations.<br>
                        <a href="https://ved3dcreations.com/unsubscribe?email={email}" style="color: #666;">Unsubscribe</a>
                    </p>
                </div>
            </body>
            </html>
            """
            await send_email(email, f"New Product: {product.name}", product_html)
            await asyncio.sleep(0.5)
    except Exception as e:
        logger.error(f"Failed to send subscriber notifications: {str(e)}")

@router.post("/products", dependencies=[Depends(get_admin_user)])
async def create_product(product_data: ProductCreate, background_tasks: BackgroundTasks):
    product = Product(
        name=product_data.name,
        slug=generate_slug(product_data.name),
        description=product_data.description,
        price=product_data.price,
        category_id=product_data.category_id,
        images=product_data.images or [],
        youtube_url=product_data.youtube_url,
        tags=product_data.tags or [],
        colors=product_data.colors or []
    )
    
    doc = product.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    
    await db.products.insert_one(doc)
    background_tasks.add_task(notify_subscribers, product)
    return product

@router.get("/products", response_model=List[Product])
async def get_products(
    category_id: Optional[str] = None, 
    category_slug: Optional[str] = None,
    search: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None
):
    query = {}
    if category_id:
        query["category_id"] = category_id
    elif category_slug:
        cat = await db.categories.find_one({"slug": category_slug})
        if cat:
            query["category_id"] = cat["id"]
        else:
            return []
    
    if min_price is not None or max_price is not None:
        query["price"] = {}
        if min_price is not None:
            query["price"]["$gte"] = min_price
        if max_price is not None:
            query["price"]["$lte"] = max_price
    
    if search:
        escaped_search = re.escape(search)
        query["$or"] = [
            {"name": {"$regex": escaped_search, "$options": "i"}},
            {"description": {"$regex": escaped_search, "$options": "i"}},
            {"tags": {"$in": [search]}},
            {"tags": {"$regex": escaped_search, "$options": "i"}}
        ]
    
    products = await db.products.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    await attach_ratings_to_products(products)
    for prod in products:
        if isinstance(prod.get("created_at"), str):
            prod["created_at"] = datetime.fromisoformat(prod["created_at"])
    return products

@router.get("/products/{product_id}", response_model=Product)
async def get_product(product_id: str):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    await attach_ratings_to_products([product])
    if isinstance(product.get("created_at"), str):
        product["created_at"] = datetime.fromisoformat(product["created_at"])
    return product

@router.get("/products/slug/{slug}", response_model=Product)
async def get_product_by_slug(slug: str):
    product = await db.products.find_one({"slug": slug}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    await attach_ratings_to_products([product])
    if isinstance(product.get("created_at"), str):
        product["created_at"] = datetime.fromisoformat(product["created_at"])
    return product

@router.put("/products/{product_id}", dependencies=[Depends(get_admin_user)])
async def update_product(product_id: str, product_data: ProductCreate):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    update_data = product_data.model_dump(exclude_unset=True)
    if "name" in update_data:
        update_data["slug"] = generate_slug(update_data["name"])
        
    await db.products.update_one({"id": product_id}, {"$set": update_data})
    return {"message": "Product updated"}

@router.delete("/products/{product_id}", dependencies=[Depends(get_admin_user)])
async def delete_product(product_id: str):
    result = await db.products.delete_one({"id": product_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product deleted"}

# --- Reviews ---

@router.post("/products/{product_id}/reviews")
async def create_review(product_id: str, review_data: ReviewCreate, current_user: dict = Depends(get_current_user)):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    delivered_order = await db.orders.find_one({
        "user_id": current_user["id"],
        "order_status": "delivered",
        "items.product_id": product_id
    })
    
    if not delivered_order:
        raise HTTPException(status_code=403, detail="You can only review products from delivered orders")
    
    existing_review = await db.reviews.find_one({
        "user_id": current_user["id"],
        "product_id": product_id
    })
    
    if existing_review:
        raise HTTPException(status_code=400, detail="You have already reviewed this product")
    
    review = Review(
        product_id=product_id,
        user_id=current_user["id"],
        user_name=current_user["name"],
        rating=review_data.rating,
        comment=review_data.comment
    )
    
    doc = review.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.reviews.insert_one(doc)
    return review

@router.get("/products/slug/{slug}/reviews", response_model=List[Review])
async def get_product_reviews_by_slug(slug: str):
    product = await db.products.find_one({"slug": slug}, {"id": 1})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    product_id = product["id"]
    reviews = await db.reviews.find({"product_id": product_id}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    for review in reviews:
        if isinstance(review.get("created_at"), str):
            review["created_at"] = datetime.fromisoformat(review["created_at"])
    return reviews
