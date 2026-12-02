from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone
import cloudinary
from .core.config import settings
from .core.database import db, client
from .core.middleware import RateLimitMiddleware
from .core.tasks import cleanup_pending_orders, customer_emails_loop
from .core.security import hash_password
from .models.schemas import User
from .routes import auth, products, cart, orders, admin, core, chat, referral, designs, coupons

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

@asynccontextmanager
async def lifespan(app: FastAPI):
    await startup()
    yield
    client.close()
    logger.info("Database connection closed")


app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # Frontend toasts show `detail` directly, so return one readable sentence.
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", []) if p not in ("body", "query", "path"))
    message = first.get("msg", "Invalid request").removeprefix("Value error, ")
    detail = f"{field}: {message}" if field else message
    return JSONResponse(status_code=422, content={"detail": detail})

# Middleware
origins = settings.ALLOWED_ORIGINS

logger.info(f"Allowed CORS origins: {origins}")

# Rate limiting should be inner
app.add_middleware(RateLimitMiddleware)

# CORSMiddleware should be added LAST to be the OUTERMOST middleware
# This ensures it handles CORS for all responses, including those from other middlewares
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    # Needed so the browser stores the shared login cookie from /auth/login.
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"]
)

# Routes
app.include_router(core.router, prefix="/api", tags=["core"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(products.router, prefix="/api", tags=["products"])
app.include_router(cart.router, prefix="/api/cart", tags=["cart"])
app.include_router(orders.router, prefix="/api/orders", tags=["orders"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(referral.router, prefix="/api/referral", tags=["referral"])
app.include_router(designs.router, prefix="/api/designs", tags=["designs"])
app.include_router(designs.admin_router, prefix="/api/admin/designs", tags=["designs"])
app.include_router(coupons.router, prefix="/api/coupons", tags=["coupons"])
app.include_router(coupons.admin_router, prefix="/api/admin/coupons", tags=["coupons"])

async def startup():
    # Create DB Indexes for performance and cost minimization
    try:
        await db.products.create_index("slug", unique=True)
        await db.products.create_index("id", unique=True)
        await db.products.create_index("category_id")
        
        await db.categories.create_index("slug", unique=True)
        await db.categories.create_index("id", unique=True)
        
        await db.users.create_index("email", unique=True)
        await db.users.create_index("id", unique=True)
        
        await db.orders.create_index("id", unique=True)
        await db.orders.create_index("user_id")
        await db.orders.create_index("created_at")
        await db.orders.create_index("razorpay_order_id", sparse=True)
        await db.orders.create_index("razorpay_payment_id", sparse=True)
        await db.orders.create_index([("payment_status", 1), ("payment_method", 1), ("created_at", 1)])
        await db.referrals.create_index([("referrer_id", 1), ("created_at", 1)])
        await db.password_reset_tokens.create_index("token")
        await db.custom_designs.create_index("id", unique=True)
        await db.custom_designs.create_index("user_id")
        await db.coupons.create_index("code", unique=True)
        await db.coupons.create_index("id", unique=True)
        await db.coupon_redemptions.create_index([("coupon_id", 1), ("user_id", 1)])
        await db.coupon_redemptions.create_index("order_id")
        
        await db.carts.create_index("user_id", unique=True)
        
        await db.reviews.create_index([("product_id", 1), ("user_id", 1)])
        
        logger.info("Database indexes initialized")
    except Exception as e:
        logger.error(f"Failed to initialize database indexes: {e}")

    # Background tasks
    asyncio.create_task(cleanup_pending_orders())
    asyncio.create_task(customer_emails_loop())
    
    # Optional admin bootstrap. Create only when explicit credentials are provided.
    admin_email = os.environ.get("DEFAULT_ADMIN_EMAIL")
    admin_password = os.environ.get("DEFAULT_ADMIN_PASSWORD")
    if admin_email and admin_password:
        admin_exists = await db.users.find_one({"email": admin_email.lower()})
        if not admin_exists:
            admin_user = User(
                email=admin_email.lower(),
                name=os.environ.get("DEFAULT_ADMIN_NAME", "Admin"),
                is_admin=True
            )
            doc = admin_user.model_dump()
            doc["password"] = hash_password(admin_password)
            doc["created_at"] = doc["created_at"].isoformat()
            await db.users.insert_one(doc)
            logger.info("Initial admin created from environment configuration")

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

@app.get("/")
async def root():
    return {"message": "Welcome to Ved3D Creations API"}

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0"
    }
