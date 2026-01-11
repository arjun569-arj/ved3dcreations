from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import logging
import uuid
from datetime import datetime, timezone
import cloudinary
from .core.config import settings
from .core.database import db, client
from .core.middleware import RateLimitMiddleware
from .core.tasks import cleanup_pending_orders, generate_sitemap
from .core.security import hash_password
from .models.schemas import User
from .routes import auth, products, cart, orders, admin, core

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configure Cloudinary
cloudinary.config(
    cloud_name=settings.CLOUDINARY_CLOUD_NAME,
    api_key=settings.CLOUDINARY_API_KEY,
    api_secret=settings.CLOUDINARY_API_SECRET,
    secure=True
)

app = FastAPI(title=settings.PROJECT_NAME)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://www.ved3dcreations.com",
        "https://ved3dcreations.com",
        "https://ved3dcreations.vercel.app",
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware, max_requests=100, window_seconds=60)

# Routes
app.include_router(core.router, prefix="/api", tags=["core"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(auth.router, prefix="/api", tags=["auth-alias"])
app.include_router(products.router, prefix="/api", tags=["products"])
app.include_router(cart.router, prefix="/api/cart", tags=["cart"])
app.include_router(orders.router, prefix="/api/orders", tags=["orders"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])

@app.on_event("startup")
async def startup_event():
    # Background tasks
    asyncio.create_task(cleanup_pending_orders())
    asyncio.create_task(generate_sitemap())
    
    # Initialize DB with admin and default data if needed
    admin_email = "admin@3dstore.com"
    admin_exists = await db.users.find_one({"email": admin_email})
    if not admin_exists:
        admin_user = User(
            email=admin_email,
            name="Admin",
            is_admin=True
        )
        doc = admin_user.model_dump()
        doc["password"] = hash_password("Admin@123")
        doc["created_at"] = doc["created_at"].isoformat()
        await db.users.insert_one(doc)
        logger.info("Default admin created: admin@3dstore.com / Admin@123")

    # Default hero images
    hero_count = await db.hero_images.count_documents({})
    if hero_count == 0:
        default_heroes = [
            {
                "url": "https://images.unsplash.com/photo-1620062110593-4b3c37545aff?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1NzZ8MHwxfHNlYXJjaHwyfHwzZCUyMHByaW50ZWQlMjBhcnRpY3VsYXRlZCUyMGRyYWdvbiUyMHRveXxlbnwwfHx8fDE3Njc4OTYxMDd8MA&ixlib=rb-4.1.0&q=85",
                "title": "Articulated Dragon",
                "description": "Exquisite 3D printed articulated dragon",
                "order": 0,
                "created_at": datetime.now(timezone.utc).isoformat()
            },
        ]
        for hero in default_heroes:
            hero["id"] = str(uuid.uuid4())
            await db.hero_images.insert_one(hero)

@app.on_event("shutdown")
async def shutdown_event():
    client.close()
    logger.info("Database connection closed")

@app.get("/")
async def root():
    return {"message": "Welcome to Ved3D Creations API"}
