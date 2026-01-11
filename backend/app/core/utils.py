import re
from typing import List
from .database import db

def generate_slug(name: str) -> str:
    # Convert to lowercase, replace spaces with hyphens, remove non-alphanumeric except hyphens
    slug = name.lower().strip().replace(" ", "-")
    slug = re.sub(r'[^a-z0-9-]', '', slug)
    # Remove multiple consecutive hyphens
    slug = re.sub(r'-+', '-', slug)
    return slug

async def attach_ratings_to_products(products: List[dict]):
    for prod in products:
        product_id = prod["id"]
        reviews = await db.reviews.find({"product_id": product_id}).to_list(1000)
        if reviews:
            ratings = [r["rating"] for r in reviews]
            prod["average_rating"] = sum(ratings) / len(ratings)
            prod["review_count"] = len(ratings)
        else:
            prod["average_rating"] = 0.0
            prod["review_count"] = 0
