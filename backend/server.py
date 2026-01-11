from fastapi import FastAPI, APIRouter, HTTPException, Depends, status, UploadFile, File, Request, BackgroundTasks, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import time
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Dict
import uuid
from datetime import datetime, timezone, timedelta
import jwt
from passlib.context import CryptContext
import razorpay
import base64
import re
import asyncio
from io import BytesIO
from PIL import Image
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import certifi
import cloudinary
import cloudinary.uploader
import mailtrap as mt

# Fix for pyOpenSSL/cryptography compatibility issues in some environments
try:
    import pymongo
    pymongo.has_c_extension() # Ensure it's initialized
except:
    pass

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

cloudinary.config(
    cloud_name=os.environ.get('CLOUDINARY_CLOUD_NAME'),
    api_key=os.environ.get('CLOUDINARY_API_KEY'),
    api_secret=os.environ.get('CLOUDINARY_API_SECRET'),
    secure=True
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
# Use certifi for Atlas connections on macOS to avoid SSL errors
if "mongodb+srv" in mongo_url:
    client = AsyncIOMotorClient(mongo_url, tlsCAFile=certifi.where())
else:
    client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get('DB_NAME', 'test_database')]

# Simple in-memory rate limiting
class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_requests: int = 5, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: Dict[str, List[float]] = {}

    async def dispatch(self, request: Request, call_next):
        # Only rate limit auth and sensitive endpoints
        path = request.url.path
        if any(p in path for p in ["/api/auth/login", "/api/auth/register", "/api/auth/forgot-password", "/api/upload"]):
            client_ip = request.client.host
            now = time.time()
            
            if client_ip not in self.requests:
                self.requests[client_ip] = []
            
            # Clean old requests
            self.requests[client_ip] = [req_time for req_time in self.requests[client_ip] if now - req_time < self.window_seconds]
            
            if len(self.requests[client_ip]) >= self.max_requests:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please try again later."}
                )
            
            self.requests[client_ip].append(now)
            
        return await call_next(request)

app = FastAPI()
app.add_middleware(RateLimitMiddleware, max_requests=10, window_seconds=60)
api_router = APIRouter(prefix="/api")

@app.on_event("startup")
async def startup_event():
    # Start the background task for cleanup
    asyncio.create_task(cleanup_pending_orders())
    # Generate initial sitemap
    asyncio.create_task(generate_sitemap())

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

JWT_SECRET = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', 'rzp_test_dummy')
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', 'dummy_secret')
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
MAILTRAP_API_KEY = os.environ.get('MAILTRAP_API_KEY')



async def send_email(to_email: str, subject: str, html_content: str):
    """Send email using mailtrap"""
    
    try:
        mail = mt.Mail(
                        sender=mt.Address(email="hello@ved3dcreations.com", name="Ved3dCreations"),
                        to=[mt.Address(email=to_email)],
                        subject=subject,
                        html=html_content,
                        category="Integration Test",
                    )
        client = mt.MailtrapClient(token=MAILTRAP_API_KEY)
        response = client.send(mail)
        print(response)
        logger.info(f"Email sent successfully to {to_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {str(e)}")
        return False

async def cleanup_pending_orders():
    """Background task to mark stale pending orders as failed"""
    while True:
        try:
            # Look for orders that are 'pending', payment_method 'razorpay' 
            # and older than 30 minutes
            time_threshold = datetime.now(timezone.utc) - timedelta(minutes=30)
            
            cursor = db.orders.find({
                "payment_status": "pending",
                "payment_method": "razorpay",
                "created_at": {"$lt": time_threshold.isoformat()}
            })
            
            async for order in cursor:
                logger.info(f"Marking stale order {order['id']} as payment failed")
                await db.orders.update_one(
                    {"id": order["id"]},
                    {"$set": {"payment_status": "payment failed"}}
                )
                
                # Try to send failure email
                try:
                    user = await db.users.find_one({"id": order["user_id"]})
                    if user and user.get("email"):
                        failure_html = f"""
                        <html>
                        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                                <h2 style="color: #ef4444;">Payment Failed ❌</h2>
                                <p>Hi {user.get('name', 'Customer')},</p>
                                <p>We noticed that your payment for order #{order['id'][:8].upper()} was not completed.</p>
                                
                                <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
                                    <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                                    <p><strong>Amount:</strong> ₹{order['total_amount']:.2f}</p>
                                    <p><strong>Status:</strong> Automatically marked as failed due to inactivity.</p>
                                </div>
                                
                                <p>You can try placing your order again from your cart or contact us if you face any issues.</p>
                                
                                <p style="margin-top: 30px;">
                                    <a href="https://ved3dcreations.com/cart" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Go to Cart</a>
                                </p>
                                
                                <p style="margin-top: 30px; color: #666; font-size: 14px;">
                                    Need help? Contact us:<br>
                                    📧 ved3dcreations@gmail.com<br>
                                    📞 8553552031 / 9148452031
                                </p>
                            </div>
                        </body>
                        </html>
                        """
                        await send_email(user["email"], f"Payment Status Update - Ved3dCreations #{order['id'][:8].upper()}", failure_html)
                except Exception as e:
                    logger.error(f"Failed to send cleanup failure email: {str(e)}")

        except Exception as e:
            logger.error(f"Error in cleanup_pending_orders task: {str(e)}")
        
        # Run every 15 minutes
        await asyncio.sleep(15 * 60)

class UserRegister(BaseModel):
    email: EmailStr
    password: str
    name: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class AdminChangePassword(BaseModel):
    current_password: str
    new_password: str

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    name: str
    is_admin: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CategoryCreate(BaseModel):
    name: str
    description: Optional[str] = None
    image: Optional[str] = None

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    image: Optional[str] = None

class Category(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    image: Optional[str] = None
    slug: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ProductCreate(BaseModel):
    name: str
    description: str
    price: float
    category_id: str
    images: Optional[List[str]] = None
    youtube_url: Optional[str] = None
    tags: Optional[List[str]] = None
    colors: Optional[List[str]] = None

class Product(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    slug: str
    description: str
    price: float
    category_id: str
    images: List[str] = []
    youtube_url: Optional[str] = None
    tags: List[str] = []
    colors: List[str] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    average_rating: float = 0.0
    review_count: int = 0

class CartItem(BaseModel):
    product_id: str
    quantity: int
    color: Optional[str] = None
    note: Optional[str] = None

class Cart(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[CartItem] = []
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderCreate(BaseModel):
    items: List[CartItem]
    payment_method: str
    total_amount: float
    shipping_address: dict
    razorpay_payment_id: Optional[str] = None
    razorpay_order_id: Optional[str] = None

class Order(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[CartItem]
    total_amount: float
    shipping_address: dict
    payment_method: str
    payment_status: str = "pending"
    order_status: str = "placed"
    tracking_number: Optional[str] = None
    courier_service: Optional[str] = None
    delivery_timeframe: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    razorpay_order_id: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class HeroImage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    url: str
    title: Optional[str] = None
    description: Optional[str] = None
    order: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class HeroImageCreate(BaseModel):
    url: str
    title: Optional[str] = None
    description: Optional[str] = None
    order: int = 0

class EmailSubscription(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    subscribed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ContactMessage(BaseModel):
    name: str
    email: EmailStr
    subject: str
    message: str

class PasswordResetToken(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    token: str = Field(default_factory=lambda: str(uuid.uuid4()))
    expires_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc) + timedelta(hours=1))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    used: bool = False

class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str

class Review(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    product_id: str
    user_id: str
    user_name: str
    rating: int
    comment: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Settings(BaseModel):
    razorpay_enabled: bool = True
    announcement_message: Optional[str] = ""
    announcement_enabled: bool = False

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def generate_slug(name: str) -> str:
    # Convert to lowercase, replace spaces with hyphens, remove non-alphanumeric except hyphens
    slug = name.lower().strip().replace(" ", "-")
    slug = re.sub(r'[^a-z0-9-]', '', slug)
    # Remove multiple consecutive hyphens
    slug = re.sub(r'-+', '-', slug)
    return slug

def create_token(user_id: str, email: str, is_admin: bool = False) -> str:
    payload = {
        "user_id": user_id,
        "email": email,
        "is_admin": is_admin,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token payload")
            
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_admin_user(current_user: dict = Depends(get_current_user)):
    if not current_user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user

async def attach_ratings_to_products(products: List[dict]):
    for prod in products:
        product_id = prod["id"]
        reviews = await db.reviews.find({"product_id": product_id}).to_list(1000)
        if reviews:
            prod["review_count"] = len(reviews)
            prod["average_rating"] = sum(r["rating"] for r in reviews) / len(reviews)
        else:
            prod["review_count"] = 0
            prod["average_rating"] = 0.0
    return products

@api_router.get("/settings")
async def get_settings():
    settings = await db.settings.find_one({}, {"_id": 0})
    if not settings:
        settings = {
            "razorpay_enabled": True,
            "announcement_message": "",
            "announcement_enabled": False
        }
    
    # Add public Razorpay Key ID
    settings["razorpay_key_id"] = RAZORPAY_KEY_ID
    return settings

@api_router.post("/auth/register")
async def register(user_data: UserRegister):
    email_lower = user_data.email.lower()
    existing = await db.users.find_one({"email": email_lower}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user = User(
        email=email_lower,
        name=user_data.name,
        is_admin=False
    )
    
    doc = user.model_dump()
    doc["password"] = hash_password(user_data.password)
    doc["created_at"] = doc["created_at"].isoformat()
    
    await db.users.insert_one(doc)
    
    # Send welcome email
    welcome_html = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #8b5cf6;">Welcome to Ved3dCreations! 🎉</h2>
            <p>Hi {user_data.name},</p>
            <p>Thank you for registering with Ved3dCreations! We're excited to have you as part of our community.</p>
            <p>Explore our unique collection of 3D printed products and bring your imagination to life.</p>
            <p style="margin-top: 30px;">
                <a href="https://ved3dcreations.com/products" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Browse Products</a>
            </p>
            <p style="margin-top: 30px; color: #666; font-size: 14px;">
                Need help? Contact us:<br>
                📧 ved3dcreations@gmail.com<br>
                📞 8553552031 / 9148452031
            </p>
        </div>
    </body>
    </html>
    """
    await send_email(user_data.email, "Welcome to Ved3dCreations!", welcome_html)
    
    token = create_token(user.id, user.email, user.is_admin)
    return {"token": token, "user": user.model_dump()}

@api_router.post("/auth/login")
async def login(credentials: UserLogin):
    email_lower = credentials.email.lower()
    user_doc = await db.users.find_one({"email": email_lower}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not verify_password(credentials.password, user_doc["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    del user_doc["password"]
    token = create_token(user_doc["id"], user_doc["email"], user_doc.get("is_admin", False))
    return {"token": token, "user": user_doc}

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return current_user

@api_router.get("/hero-images", response_model=List[HeroImage])
async def get_hero_images():
    images = await db.hero_images.find({}, {"_id": 0}).sort("order", 1).to_list(100)
    for img in images:
        if isinstance(img.get("created_at"), str):
            img["created_at"] = datetime.fromisoformat(img["created_at"])
    return images

@api_router.post("/hero-images", dependencies=[Depends(get_admin_user)])
async def create_hero_image(image_data: HeroImageCreate):
    image = HeroImage(
        url=image_data.url,
        title=image_data.title,
        description=image_data.description,
        order=image_data.order
    )
    doc = image.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.hero_images.insert_one(doc)
    return image

@api_router.put("/hero-images/{image_id}", dependencies=[Depends(get_admin_user)])
async def update_hero_image(image_id: str, image_data: HeroImageCreate):
    update_data = image_data.model_dump(exclude_unset=True)
    result = await db.hero_images.update_one({"id": image_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Hero image not found")
    return {"message": "Hero image updated"}

@api_router.delete("/hero-images/{image_id}", dependencies=[Depends(get_admin_user)])
async def delete_hero_image(image_id: str):
    result = await db.hero_images.delete_one({"id": image_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Hero image not found")
    return {"message": "Hero image deleted"}

@api_router.post("/upload")
async def upload_file(file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    """Upload a file to Cloudinary and return its URL"""
    try:
        # Upload to cloudinary
        upload_result = cloudinary.uploader.upload(
            file.file,
            folder="ved3dcreations",
            resource_type="auto"
        )
        
        return {"url": upload_result["secure_url"]}
    except Exception as e:
        logger.error(f"Cloudinary upload failed: {str(e)}")
        raise HTTPException(status_code=500, detail="Could not upload file to Cloudinary")

@api_router.post("/categories", dependencies=[Depends(get_admin_user)])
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
    await generate_sitemap()
    return category

@api_router.get("/categories", response_model=List[Category])
async def get_categories():
    categories = await db.categories.find({}, {"_id": 0}).to_list(100)
    for cat in categories:
        if isinstance(cat.get("created_at"), str):
            cat["created_at"] = datetime.fromisoformat(cat["created_at"])
    return categories

@api_router.patch("/categories/{category_id}", dependencies=[Depends(get_admin_user)])
async def update_category(category_id: str, category_data: CategoryUpdate):
    update_data = {k: v for k, v in category_data.model_dump().items() if v is not None}
    
    if "name" in update_data:
        update_data["slug"] = update_data["name"].lower().replace(" ", "-")
        
    result = await db.categories.update_one({"id": category_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    
    await generate_sitemap()
    updated_category = await db.categories.find_one({"id": category_id}, {"_id": 0})
    if isinstance(updated_category.get("created_at"), str):
        updated_category["created_at"] = datetime.fromisoformat(updated_category["created_at"])
    return updated_category

@api_router.delete("/categories/{category_id}", dependencies=[Depends(get_admin_user)])
async def delete_category(category_id: str):
    # Check if any products are using this category
    product_count = await db.products.count_documents({"category_id": category_id})
    if product_count > 0:
        raise HTTPException(status_code=400, detail="Cannot delete category with associated products")
        
    result = await db.categories.delete_one({"id": category_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    await generate_sitemap()
    return {"message": "Category deleted successfully"}

async def notify_subscribers(product: Product):
    """Background task to notify subscribers about a new product"""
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
            # Add a small delay between emails to avoid being flagged as spam
            await asyncio.sleep(0.5)
    except Exception as e:
        logger.error(f"Failed to send subscriber notifications: {str(e)}")

@api_router.post("/products", dependencies=[Depends(get_admin_user)])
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
    await generate_sitemap()
    
    # Send notification to subscribers in background
    background_tasks.add_task(notify_subscribers, product)

    return product

@api_router.post("/products/{product_id}/images", dependencies=[Depends(get_admin_user)])
async def upload_product_image(product_id: str, image_data: dict):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    images = product.get("images", [])
    images.append(image_data["url"])
    
    await db.products.update_one({"id": product_id}, {"$set": {"images": images}})
    await generate_sitemap()
    return {"message": "Image added", "images": images}

@api_router.get("/products", response_model=List[Product])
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

@api_router.get("/products/{product_id}", response_model=Product)
async def get_product(product_id: str):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    await attach_ratings_to_products([product])
    
    if isinstance(product.get("created_at"), str):
        product["created_at"] = datetime.fromisoformat(product["created_at"])
    return product

@api_router.get("/products/slug/{slug}", response_model=Product)
async def get_product_by_slug(slug: str):
    product = await db.products.find_one({"slug": slug}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    await attach_ratings_to_products([product])
    
    if isinstance(product.get("created_at"), str):
        product["created_at"] = datetime.fromisoformat(product["created_at"])
    return product

@api_router.post("/products/{product_id}/reviews")
async def create_review(product_id: str, review_data: ReviewCreate, current_user: dict = Depends(get_current_user)):
    # Check if product exists
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if user has a delivered order for this product
    delivered_order = await db.orders.find_one({
        "user_id": current_user["id"],
        "order_status": "delivered",
        "items.product_id": product_id
    })
    
    if not delivered_order:
        raise HTTPException(
            status_code=403, 
            detail="You can only review products from delivered orders"
        )
    
    # Check if user already reviewed this product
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

@api_router.get("/products/slug/{slug}/reviews", response_model=List[Review])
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

@api_router.get("/products/{product_id}/reviews", response_model=List[Review])
async def get_product_reviews(product_id: str):
    reviews = await db.reviews.find({"product_id": product_id}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    for review in reviews:
        if isinstance(review.get("created_at"), str):
            review["created_at"] = datetime.fromisoformat(review["created_at"])
    return reviews

@api_router.put("/products/{product_id}", dependencies=[Depends(get_admin_user)])
async def update_product(product_id: str, product_data: ProductCreate):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    update_data = product_data.model_dump(exclude_unset=True)
    if "name" in update_data:
        update_data["slug"] = generate_slug(update_data["name"])
        
    await db.products.update_one({"id": product_id}, {"$set": update_data})
    await generate_sitemap()
    return {"message": "Product updated"}

@api_router.delete("/products/{product_id}", dependencies=[Depends(get_admin_user)])
async def delete_product(product_id: str):
    result = await db.products.delete_one({"id": product_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    await generate_sitemap()
    return {"message": "Product deleted"}

@api_router.post("/cart/add")
async def add_to_cart(item: CartItem, current_user: dict = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    
    if not cart:
        cart = Cart(user_id=current_user["id"], items=[item.model_dump()]).model_dump()
        cart["updated_at"] = cart["updated_at"].isoformat()
        await db.carts.insert_one(cart)
    else:
        items = cart.get("items", [])
        found = False
        for i in items:
            if i["product_id"] == item.product_id and (i.get("color") or None) == (item.color or None) and (i.get("note") or None) == (item.note or None):
                i["quantity"] += item.quantity
                found = True
                break
        
        if not found:
            items.append(item.model_dump())
        
        await db.carts.update_one(
            {"user_id": current_user["id"]},
            {"$set": {"items": items, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
    
    return {"message": "Item added to cart"}

@api_router.put("/cart/update")
async def update_cart_quantity(item: CartItem, current_user: dict = Depends(get_current_user)):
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

@api_router.get("/cart")
async def get_cart(current_user: dict = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user["id"]}, {"_id": 0})
    if not cart:
        return {"items": []}
    return cart

@api_router.delete("/cart/item/{product_id}")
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
            {"$set": {"items": items}}
        )
    return {"message": "Item removed"}

async def calculate_order_total(items: List[CartItem], shipping_address: dict):
    subtotal = 0
    for item in items:
        product = await db.products.find_one({"id": item.product_id})
        if product:
            subtotal += product["price"] * item.quantity
    
    city = shipping_address.get("city", "").lower()
    is_bangalore = "bangalore" in city or "bengaluru" in city
    shipping_limit = 500 if is_bangalore else 1500
    
    shipping_fee = 0 if subtotal >= shipping_limit else 150
    return subtotal + shipping_fee

@api_router.post("/orders/create-razorpay-order")
async def create_razorpay_order(amount_data: dict, current_user: dict = Depends(get_current_user)):
    settings = await get_settings()
    if not settings.get("razorpay_enabled", True):
        raise HTTPException(status_code=400, detail="Razorpay is currently disabled")
    
    # Verify amount if items and shipping_address are provided
    # Otherwise trust the provided amount (for backward compatibility if needed)
    amount = amount_data.get("amount")
    if "items" in amount_data and "shipping_address" in amount_data:
        # Re-map items to CartItem if they are dicts
        items = [CartItem(**item) if isinstance(item, dict) else item for item in amount_data["items"]]
        calculated_amount = await calculate_order_total(items, amount_data["shipping_address"])
        amount = calculated_amount

    amount_paise = int(amount * 100)
    
    try:
        razor_order = razorpay_client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "payment_capture": 1
        })
        return razor_order
    except Exception as e:
        logger.error(f"Failed to create Razorpay order: {str(e)}")
        # In test mode or when razorpay fails, we can return a mock order id for development
        if "rzp_test" in RAZORPAY_KEY_ID:
            return {"id": "order_test_" + str(uuid.uuid4())[:8], "amount": amount_paise, "currency": "INR"}
        raise HTTPException(status_code=500, detail="Failed to create payment order")

async def send_order_notifications(order: Order, current_user: dict, populated_items: List[dict]):
    """Background task to send order notifications to admin and user"""
    # Send notification to admins
    try:
        admin_emails = os.environ.get('ADMIN_EMAILS', 'ved3dcreations@gmail.com,arjun569@gmail.com').split(',')
        admin_order_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #8b5cf6;">New Order Received! 💰</h2>
                <p>A new order has been placed by {current_user['name']} ({current_user['email']}).</p>
                
                <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Order Details</h3>
                    <p><strong>Order ID:</strong> {order.id.upper()}</p>
                    <p><strong>Total Amount:</strong> ₹{order.total_amount:.2f}</p>
                    <p><strong>Payment Method:</strong> {order.payment_method.upper()}</p>
                    <p><strong>Payment Status:</strong> {order.payment_status}</p>
                </div>
                
                {f"""
                <div style="background-color: #fff4e5; padding: 20px; border-radius: 10px; margin: 20px 0; border: 1px solid #ffd599;">
                    <h3 style="margin-top: 0; color: #b25e09;">⚠️ Customer Notes / Instructions</h3>
                    {''.join([f'<p><strong>{item.get("product_name", "Product")}:</strong> {item.get("note")}</p>' for item in populated_items if item.get("note")])}
                </div>
                """ if any(item.get("note") for item in populated_items) else ""}
                
                <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Shipping Address</h3>
                    <p>
                        {order.shipping_address.get('fullName', 'N/A')}<br>
                        {order.shipping_address.get('address', 'N/A')}<br>
                        {order.shipping_address.get('city', 'N/A')}, {order.shipping_address.get('state', 'N/A')} - {order.shipping_address.get('pincode', 'N/A')}<br>
                        Phone: {order.shipping_address.get('phone', 'N/A')}
                    </p>
                </div>
                
                <p style="margin-top: 30px;">
                    <a href="https://ved3dcreations.com/admin/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">View in Admin Dashboard</a>
                </p>
            </div>
        </body>
        </html>
        """
        for admin_email in admin_emails:
            await send_email(admin_email.strip(), f"New Order: {order.id[:8].upper()}", admin_order_html)
    except Exception as e:
        logger.error(f"Failed to send admin order notifications: {str(e)}")

    # Send order confirmation email only for paid or COD orders
    if order.payment_status in ["paid", "Cash on Delivery"]:
        try:
            order_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #8b5cf6;">Order Confirmation 🎉</h2>
                    <p>Hi {current_user['name']},</p>
                    <p>Thank you for your order! We've received your order and will process it shortly.</p>
                    
                    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <h3 style="margin-top: 0;">Order Details</h3>
                        <p><strong>Order ID:</strong> {order.id[:8].upper()}</p>
                        <p><strong>Total Amount:</strong> ₹{order.total_amount:.2f}</p>
                        <p><strong>Payment Method:</strong> {order.payment_method.upper()}</p>
                        <p><strong>Items:</strong> {len(order.items)} item(s)</p>
                    </div>
                    
                    <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <h3 style="margin-top: 0;">Shipping Address</h3>
                        <p>
                            {order.shipping_address['fullName']}<br>
                            {order.shipping_address['address']}<br>
                            {order.shipping_address['city']}, {order.shipping_address['state']} - {order.shipping_address['pincode']}<br>
                            Phone: {order.shipping_address['phone']}
                        </p>
                    </div>
                    
                    <p>We'll send you another email when your order ships.</p>
                    
                    <p style="margin-top: 30px; color: #666; font-size: 14px;">
                        Questions? Contact us:<br>
                        📧 ved3dcreations@gmail.com<br>
                        📞 8553552031 / 9148452031
                    </p>
                </div>
            </body>
            </html>
            """
            await send_email(current_user["email"], f"Order Confirmation - Ved3dCreations #{order.id[:8].upper()}", order_html)
        except Exception as e:
            logger.error(f"Failed to send user order confirmation: {str(e)}")

@api_router.post("/orders")
async def create_order(order_data: OrderCreate, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    # Recalculate total for security
    total_amount = await calculate_order_total(order_data.items, order_data.shipping_address)
    
    # Determine initial payment status
    if order_data.payment_method == "cod":
        payment_status = "Cash on Delivery"
    elif order_data.payment_method == "razorpay":
        # Razorpay orders always start as pending and are updated after signature verification
        payment_status = "pending"
    else:
        payment_status = "pending"

    order = Order(
        user_id=current_user["id"],
        items=order_data.items,
        total_amount=total_amount,
        shipping_address=order_data.shipping_address,
        payment_method=order_data.payment_method,
        razorpay_payment_id=order_data.razorpay_payment_id,
        razorpay_order_id=order_data.razorpay_order_id,
        payment_status=payment_status
    )
    
    doc = order.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    
    await db.orders.insert_one(doc)
    
    await db.carts.delete_one({"user_id": current_user["id"]})
    
    # Populate items for email
    populated_items = []
    for item in order.items:
        item_dict = item.model_dump()
        product = await db.products.find_one({"id": item.product_id}, {"_id": 0, "name": 1})
        if product:
            item_dict["product_name"] = product.get("name")
        populated_items.append(item_dict)

    # Send notifications in background
    background_tasks.add_task(send_order_notifications, order, current_user, populated_items)
    
    return order

@api_router.put("/orders/{order_id}/payment")
async def update_payment_status(order_id: str, payment_data: dict, current_user: dict = Depends(get_current_user)):
    payment_status = payment_data.get("payment_status")
    if payment_status not in ["pending", "paid", "payment failed", "Cash on Delivery"]:
        raise HTTPException(status_code=400, detail="Invalid payment status")
    
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Verify Razorpay signature if it's a Razorpay payment being marked as paid
    if payment_status == "paid" and order.get("payment_method") == "razorpay":
        razorpay_payment_id = payment_data.get("razorpay_payment_id")
        razorpay_order_id = payment_data.get("razorpay_order_id")
        razorpay_signature = payment_data.get("razorpay_signature")
        
        if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature]):
            # Fallback for test mode if signature is missing (optional, but safer to require it)
            if "rzp_test" in RAZORPAY_KEY_ID and not razorpay_signature:
                logger.warning(f"Razorpay signature missing for test order {order_id}, but allowing due to test mode")
            else:
                raise HTTPException(status_code=400, detail="Missing Razorpay payment details or signature")
        
        if razorpay_signature:
            try:
                razorpay_client.utility.verify_payment_signature({
                    'razorpay_order_id': razorpay_order_id,
                    'razorpay_payment_id': razorpay_payment_id,
                    'razorpay_signature': razorpay_signature
                })
            except Exception as e:
                logger.error(f"Razorpay signature verification failed for order {order_id}: {str(e)}")
                raise HTTPException(status_code=400, detail="Payment verification failed")

    update_fields = {"payment_status": payment_status}
    if "razorpay_payment_id" in payment_data:
        update_fields["razorpay_payment_id"] = payment_data["razorpay_payment_id"]
    if "razorpay_order_id" in payment_data:
        update_fields["razorpay_order_id"] = payment_data["razorpay_order_id"]
    if "razorpay_signature" in payment_data:
        update_fields["razorpay_signature"] = payment_data["razorpay_signature"]
        
    await db.orders.update_one(
        {"id": order_id},
        {"$set": update_fields}
    )
    
    # If updated to paid, send confirmation email
    if payment_status == "paid" and order.get("payment_status") != "paid":
        order_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #8b5cf6;">Order Confirmation 🎉</h2>
                <p>Hi {current_user['name']},</p>
                <p>Thank you for your order! We've received your payment and will process your order shortly.</p>
                
                <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Order Details</h3>
                    <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                    <p><strong>Total Amount:</strong> ₹{order['total_amount']:.2f}</p>
                    <p><strong>Payment Method:</strong> {order['payment_method'].upper()}</p>
                    <p><strong>Items:</strong> {len(order['items'])} item(s)</p>
                </div>
                
                <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
                    <h3 style="margin-top: 0;">Shipping Address</h3>
                    <p>
                        {order['shipping_address']['fullName']}<br>
                        {order['shipping_address']['address']}<br>
                        {order['shipping_address']['city']}, {order['shipping_address']['state']} - {order['shipping_address']['pincode']}<br>
                        Phone: {order['shipping_address']['phone']}
                    </p>
                </div>
                
                <p>We'll send you another email when your order ships.</p>
                
                <p style="margin-top: 30px; color: #666; font-size: 14px;">
                    Questions? Contact us:<br>
                    📧 ved3dcreations@gmail.com<br>
                    📞 8553552031 / 9148452031
                </p>
            </div>
        </body>
        </html>
        """
        await send_email(current_user["email"], f"Order Confirmation - Ved3dCreations #{order['id'][:8].upper()}", order_html)
    
    # If updated to payment failed, send notification email
    elif payment_status == "payment failed" and order.get("payment_status") == "pending":
        failure_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #ef4444;">Payment Failed ❌</h2>
                <p>Hi {current_user['name']},</p>
                <p>We noticed that your payment for order #{order['id'][:8].upper()} was not successful or was cancelled.</p>
                
                <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
                    <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                    <p><strong>Amount:</strong> ₹{order['total_amount']:.2f}</p>
                    <p><strong>Reason:</strong> Payment was not completed or failed at the gateway.</p>
                </div>
                
                <p>Don't worry! Your items are still in your cart, or you can try paying again from your orders page.</p>
                
                <p style="margin-top: 30px;">
                    <a href="https://ved3dcreations.com/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Go to My Orders</a>
                </p>
                
                <p style="margin-top: 30px; color: #666; font-size: 14px;">
                    Need help? Contact us:<br>
                    📧 ved3dcreations@gmail.com<br>
                    📞 8553552031 / 9148452031
                </p>
            </div>
        </body>
        </html>
        """
        await send_email(current_user["email"], f"Payment Failed - Ved3dCreations #{order['id'][:8].upper()}", failure_html)
        
    return {"message": "Payment status updated successfully"}

@api_router.get("/orders")
async def get_user_orders(current_user: dict = Depends(get_current_user)):
    orders = await db.orders.find({"user_id": current_user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    for order in orders:
        if isinstance(order.get("created_at"), str):
            order["created_at"] = datetime.fromisoformat(order["created_at"])
            
        populated_items = []
        for item in order.get("items", []):
            product = await db.products.find_one({"id": item["product_id"]}, {"_id": 0})
            if product:
                item["product_name"] = product.get("name")
                item["product_price"] = product.get("price")
                item["product_image"] = product.get("images")[0] if product.get("images") else None
            populated_items.append(item)
        order["items"] = populated_items
        
    return orders

@api_router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: str, current_user: dict = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id, "user_id": current_user["id"]}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order["order_status"] not in ["placed", "accepted"]:
        raise HTTPException(status_code=400, detail=f"Order cannot be cancelled in {order['order_status']} state")
    
    await db.orders.update_one(
        {"id": order_id},
        {"$set": {"order_status": "cancelled"}}
    )
    
    # Send cancellation email
    try:
        user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0})
        if user and user.get("email"):
            refund_info = ""
            if order.get("payment_method") == "razorpay" and order.get("payment_status") == "paid":
                refund_info = """
                <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
                    <h3 style="margin-top: 0; color: #991b1b;">Refund Information</h3>
                    <p>Since this was an online payment, your refund will be processed within <strong>4-7 business days</strong>.</p>
                </div>
                """
            
            cancel_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #ef4444;">Order Cancelled ❌</h2>
                    <p>Hi {user.get('name', 'Customer')},</p>
                    <p>Your order has been cancelled successfully.</p>
                    
                    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <h3 style="margin-top: 0;">Order Details</h3>
                        <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                        <p><strong>Status:</strong> <span style="color: #ef4444; font-weight: bold; text-transform: uppercase;">CANCELLED</span></p>
                        <p><strong>Items:</strong> {len(order.get('items', []))} item(s)</p>
                    </div>
                    
                    {refund_info}
                    
                    <p style="margin-top: 30px; color: #666; font-size: 14px;">
                        Questions? Contact us:<br>
                        📧 ved3dcreations@gmail.com<br>
                        📞 8553552031 / 9148452031
                    </p>
                </div>
            </body>
            </html>
            """
            await send_email(user["email"], "Order Cancelled - Ved3dCreations", cancel_html)
    except Exception as e:
        logger.error(f"Failed to send cancellation email: {str(e)}")
    
    return {"message": "Order cancelled successfully"}

@api_router.get("/admin/orders", dependencies=[Depends(get_admin_user)])
async def get_all_orders(status: Optional[str] = None):
    query = {}
    if status and status != "all":
        query["order_status"] = status
        
    orders = await db.orders.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    
    # Populate product details for each order
    for order in orders:
        if isinstance(order.get("created_at"), str):
            order["created_at"] = datetime.fromisoformat(order["created_at"])
            
        populated_items = []
        for item in order.get("items", []):
            product = await db.products.find_one({"id": item["product_id"]}, {"_id": 0})
            if product:
                item["product_name"] = product.get("name")
                item["product_price"] = product.get("price")
                item["product_image"] = product.get("images")[0] if product.get("images") else None
            populated_items.append(item)
        order["items"] = populated_items
        
        # Populate user email
        user = await db.users.find_one({"id": order.get("user_id")}, {"_id": 0, "email": 1})
        if user:
            order["user_email"] = user.get("email")
        
    return orders

@api_router.get("/admin/users", dependencies=[Depends(get_admin_user)])
async def get_all_users():
    users = await db.users.find({}, {"_id": 0, "password": 0}).to_list(1000)
    for user in users:
        if isinstance(user.get("created_at"), str):
            user["created_at"] = datetime.fromisoformat(user["created_at"])
    return users

@api_router.get("/admin/stats", dependencies=[Depends(get_admin_user)])
async def get_admin_stats():
    total_users = await db.users.count_documents({})
    total_orders = await db.orders.count_documents({"order_status": {"$ne": "cancelled"}, "payment_status": {"$in": ["paid", "Cash on Delivery"]}})
    total_products = await db.products.count_documents({})
    
    orders = await db.orders.find(
        {"order_status": {"$ne": "cancelled"}, "payment_status": {"$in": ["paid", "Cash on Delivery"]}}, 
        {"_id": 0, "total_amount": 1}
    ).to_list(1000)
    total_revenue = sum(order.get("total_amount", 0) for order in orders)
    
    return {
        "total_users": total_users,
        "total_orders": total_orders,
        "total_products": total_products,
        "total_revenue": total_revenue
    }

@api_router.get("/admin/analytics", dependencies=[Depends(get_admin_user)])
async def get_admin_analytics(start_date: Optional[str] = None, end_date: Optional[str] = None):
    try:
        # Build match query for filters
        match_query = {}
        
        if start_date or end_date:
            date_filter = {}
            if start_date:
                date_filter["$gte"] = start_date
            if end_date:
                date_filter["$lte"] = end_date
            match_query["created_at"] = date_filter

        # Orders by status
        pipeline = [
            {"$match": match_query} if match_query else {"$match": {}},
            {"$group": {"_id": "$order_status", "count": {"$sum": 1}}}
        ]
        orders_by_status_cursor = db.orders.aggregate(pipeline)
        orders_by_status = {item["_id"]: item["count"] async for item in orders_by_status_cursor}
        
        # Revenue by status
        pipeline = [
            {"$match": match_query} if match_query else {"$match": {}},
            {"$group": {"_id": "$order_status", "revenue": {"$sum": "$total_amount"}}}
        ]
        revenue_by_status_cursor = db.orders.aggregate(pipeline)
        revenue_by_status = {item["_id"]: item["revenue"] async for item in revenue_by_status_cursor}
        
        # Sales trends
        trend_match = match_query.copy()
        if "created_at" not in trend_match:
            thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
            trend_match["created_at"] = {"$gte": thirty_days_ago.isoformat()}
        
        trend_match["order_status"] = {"$ne": "cancelled"}
        trend_match["payment_status"] = {"$in": ["paid", "Cash on Delivery"]}
        
        pipeline = [
            {"$match": trend_match},
            {"$project": {
                "date": {"$substr": ["$created_at", 0, 10]},
                "total_amount": 1
            }},
            {"$group": {
                "_id": "$date",
                "daily_revenue": {"$sum": "$total_amount"},
                "order_count": {"$sum": 1}
            }},
            {"$sort": {"_id": 1}}
        ]
        sales_trend_cursor = db.orders.aggregate(pipeline)
        sales_trend = [item async for item in sales_trend_cursor]
        
        # Top Products
        product_match = match_query.copy()
        product_match["order_status"] = {"$ne": "cancelled"}
        product_match["payment_status"] = {"$in": ["paid", "Cash on Delivery"]}
        
        pipeline = [
            {"$match": product_match},
            {"$unwind": "$items"},
            {"$group": {
                "_id": "$items.product_id",
                "count": {"$sum": "$items.quantity"}
            }},
            {"$sort": {"count": -1}},
            {"$limit": 5}
        ]
        top_products_cursor = db.orders.aggregate(pipeline)
        top_products_raw = [item async for item in top_products_cursor]
        
        top_products = []
        for item in top_products_raw:
            product = await db.products.find_one({"id": item["_id"]}, {"_id": 0, "name": 1})
            if product:
                top_products.append({
                    "name": product["name"],
                    "count": item["count"]
                })
                
        return {
            "orders_by_status": orders_by_status,
            "revenue_by_status": revenue_by_status,
            "sales_trend": sales_trend,
            "top_products": top_products
        }
    except Exception as e:
        logger.error(f"Analytics error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/admin/settings", dependencies=[Depends(get_admin_user)])
async def get_admin_settings():
    settings = await db.settings.find_one({}, {"_id": 0})
    if not settings:
        return {
            "razorpay_enabled": True,
            "announcement_message": "",
            "announcement_enabled": False
        }
    return settings

@api_router.put("/admin/settings", dependencies=[Depends(get_admin_user)])
async def update_settings(settings_data: Settings):
    await db.settings.update_one({}, {"$set": settings_data.model_dump()}, upsert=True)
    return {"message": "Settings updated successfully"}

@api_router.post("/admin/change-password")
async def change_admin_password(data: AdminChangePassword, current_user: dict = Depends(get_admin_user)):
    user_doc = await db.users.find_one({"id": current_user["id"]})
    if not user_doc:
        raise HTTPException(status_code=404, detail="User not found")
    
    if not verify_password(data.current_password, user_doc["password"]):
        raise HTTPException(status_code=400, detail="Incorrect current password")
    
    hashed_password = hash_password(data.new_password)
    await db.users.update_one({"id": current_user["id"]}, {"$set": {"password": hashed_password}})
    return {"message": "Password updated successfully"}

@api_router.delete("/admin/users/{user_id}", dependencies=[Depends(get_admin_user)])
async def delete_user(user_id: str):
    result = await db.users.delete_one({"id": user_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}

@api_router.put("/admin/orders/{order_id}/status", dependencies=[Depends(get_admin_user)])
async def update_order_status(order_id: str, status_data: dict):
    order_status = status_data.get("order_status")
    if order_status not in ["placed", "accepted", "confirmed", "packed", "shipped", "delivered", "cancelled"]:
        raise HTTPException(status_code=400, detail="Invalid order status")
    
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    update_fields = {"order_status": order_status}
    
    # Add tracking info if provided
    if "tracking_number" in status_data:
        update_fields["tracking_number"] = status_data["tracking_number"]
    if "courier_service" in status_data:
        update_fields["courier_service"] = status_data["courier_service"]
    if "delivery_timeframe" in status_data:
        update_fields["delivery_timeframe"] = status_data["delivery_timeframe"]
    
    result = await db.orders.update_one(
        {"id": order_id},
        {"$set": update_fields}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Send status update email
    try:
        user = await db.users.find_one({"id": order["user_id"]}, {"_id": 0})
        if user and user.get("email"):
            status_colors = {
                "placed": "#3b82f6",
                "accepted": "#8b5cf6",
                "confirmed": "#8b5cf6",
                "packed": "#f59e0b",
                "shipped": "#10b981",
                "delivered": "#059669",
                "cancelled": "#ef4444"
            }
            
            status_messages = {
                "placed": "Your order has been placed successfully.",
                "accepted": "Your order has been accepted and is being processed.",
                "confirmed": "Your order has been confirmed and is being processed.",
                "packed": "Your order has been packed and is ready for shipment.",
                "shipped": "Your order has been shipped! It's on its way to you.",
                "delivered": "Your order has been delivered. Enjoy your 3D printed creations!",
                "cancelled": "Your order has been cancelled."
            }
            
            status_color = status_colors.get(order_status, "#8b5cf6")
            status_msg = status_messages.get(order_status, f"Your order status has been updated to {order_status}.")
            
            tracking_info = ""
            if "tracking_number" in update_fields and "courier_service" in update_fields:
                tracking_info = f"""
                <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #3b82f6;">
                    <h3 style="margin-top: 0; color: #1e40af;">Tracking Information</h3>
                    <p><strong>Courier:</strong> {update_fields['courier_service']}</p>
                    <p><strong>Tracking Number:</strong> {update_fields['tracking_number']}</p>
                </div>
                """
            
            delivery_info = ""
            if "delivery_timeframe" in update_fields:
                delivery_info = f"""
                <div style="background-color: #f0fdf4; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #10b981;">
                    <h3 style="margin-top: 0; color: #166534;">Delivery Timeframe</h3>
                    <p>Estimated delivery within: <strong>{update_fields['delivery_timeframe']}</strong></p>
                </div>
                """
            
            refund_info = ""
            if order_status == "cancelled" and order.get("payment_method") == "razorpay" and order.get("payment_status") == "paid":
                refund_info = """
                <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
                    <h3 style="margin-top: 0; color: #991b1b;">Refund Information</h3>
                    <p>Since this was an online payment, your refund will be processed within <strong>4-7 business days</strong>.</p>
                </div>
                """
            
            order_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: {status_color};">Order Status Updated! 📦</h2>
                    <p>Hi {user.get('name', 'Customer')},</p>
                    <p>{status_msg}</p>
                    
                    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
                        <h3 style="margin-top: 0;">Order Details</h3>
                        <p><strong>Order ID:</strong> {order['id'][:8].upper()}</p>
                        <p><strong>New Status:</strong> <span style="color: {status_color}; font-weight: bold; text-transform: uppercase;">{order_status}</span></p>
                        <p><strong>Items:</strong> {len(order.get('items', []))} item(s)</p>
                    </div>
                    
                    {delivery_info}
                    {tracking_info}
                    {refund_info}
                    
                    <p style="margin-top: 30px;">
                        <a href="https://ved3dcreations.com/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">View Order Status</a>
                    </p>
                    
                    <p style="margin-top: 30px; color: #666; font-size: 14px;">
                        Questions? Contact us:<br>
                        📧 ved3dcreations@gmail.com<br>
                        📞 8553552031 / 9148452031
                    </p>
                </div>
            </body>
            </html>
            """
            await send_email(user["email"], f"Order Status Update - #{order['id'][:8].upper()}", order_html)
    except Exception as e:
        logger.error(f"Failed to send status update email: {str(e)}")
        # Don't fail the request if email fails
    
    return {"message": "Order status updated successfully"}

@api_router.get("/profile")
async def get_profile(current_user: dict = Depends(get_current_user)):
    return current_user

@api_router.put("/profile")
async def update_profile(profile_data: dict, current_user: dict = Depends(get_current_user)):
    allowed_fields = ["name", "phone", "email", "address", "photo_url"]
    update_data = {k: v for k, v in profile_data.items() if k in allowed_fields}
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    
    if "email" in update_data and update_data["email"] != current_user["email"]:
        existing = await db.users.find_one({"email": update_data["email"]}, {"_id": 0})
        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")
    
    result = await db.users.update_one(
        {"id": current_user["id"]},
        {"$set": update_data}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    
    updated_user = await db.users.find_one({"id": current_user["id"]}, {"_id": 0, "password": 0})
    return updated_user

@api_router.post("/subscribe")
async def subscribe_email(email_data: dict):
    email = email_data.get("email")
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    
    # Check if already subscribed
    existing = await db.subscriptions.find_one({"email": email}, {"_id": 0})
    if existing:
        return {"message": "Email already subscribed"}
    
    subscription = EmailSubscription(email=email)
    doc = subscription.model_dump()
    doc["subscribed_at"] = doc["subscribed_at"].isoformat()
    
    await db.subscriptions.insert_one(doc)
    
    # Send subscription confirmation email
    welcome_html = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #8b5cf6;">Thank You for Subscribing! 🎉</h2>
            <p>Welcome to the Ved3dCreations community!</p>
            <p>You'll be the first to know about:</p>
            <ul>
                <li>New 3D printed products</li>
                <li>Special offers and discounts</li>
                <li>Exclusive collections</li>
                <li>Behind-the-scenes updates</li>
            </ul>
            <p style="margin-top: 30px;">
                <a href="https://ved3dcreations.com/products" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Explore Products</a>
            </p>
            <p style="margin-top: 30px; color: #666; font-size: 14px;">
                Contact us:<br>
                📧 ved3dcreations@gmail.com<br>
                📞 8553552031 / 9148452031
            </p>
        </div>
    </body>
    </html>
    """
    await send_email(email, "Welcome to Ved3dCreations Newsletter!", welcome_html)
    
    return {"message": "Successfully subscribed to newsletter"}
    
@api_router.get("/unsubscribe")
async def unsubscribe_email(email: str):
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    
    result = await db.subscriptions.delete_one({"email": email})
    if result.deleted_count == 0:
        return {"message": "Email not found in our subscription list"}
    
    return {"message": "Successfully unsubscribed from newsletter"}

@api_router.post("/contact")
async def contact_us(message: ContactMessage):
    # Save message to database
    doc = message.model_dump()
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    await db.contacts.insert_one(doc)
    
    # Send notification email to admin
    admin_email = "ved3dcreations@gmail.com"
    notification_html = f"""
    <html>
        <body style="font-family: sans-serif; padding: 20px;">
            <h2 style="color: #8b5cf6;">New Contact Message</h2>
            <p><strong>From:</strong> {message.name} ({message.email})</p>
            <p><strong>Subject:</strong> {message.subject}</p>
            <p><strong>Message:</strong></p>
            <div style="background: #f3f4f6; padding: 15px; border-radius: 8px;">
                {message.message}
            </div>
        </body>
    </html>
    """
    await send_email(admin_email, f"New Contact: {message.subject}", notification_html)
    
    # Send auto-reply to user
    auto_reply_html = f"""
    <html>
        <body style="font-family: sans-serif; padding: 20px;">
            <h2 style="color: #8b5cf6;">Thank you for contacting Ved3dCreations!</h2>
            <p>Hi {message.name},</p>
            <p>We've received your message regarding "<strong>{message.subject}</strong>". Our team will review it and get back to you as soon as possible.</p>
            <br>
            <p>Best regards,<br>The Ved3dCreations Team</p>
        </body>
    </html>
    """
    await send_email(message.email, "Message Received - Ved3dCreations", auto_reply_html)
    
    return {"message": "Message sent successfully"}

@api_router.get("/admin/subscriptions", dependencies=[Depends(get_admin_user)])
async def get_subscriptions():
    subscriptions = await db.subscriptions.find({}, {"_id": 0}).to_list(1000)
    return subscriptions

@api_router.post("/auth/forgot-password")
async def forgot_password(email_data: dict):
    email = email_data.get("email")
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    
    user = await db.users.find_one({"email": email}, {"_id": 0})
    if not user:
        # Don't reveal if email exists or not for security
        return {"message": "If the email exists, a password reset link has been sent"}
    
    # Create reset token
    reset_token = PasswordResetToken(user_id=user["id"])
    doc = reset_token.model_dump()
    doc["expires_at"] = doc["expires_at"].isoformat()
    doc["created_at"] = doc["created_at"].isoformat()
    
    await db.password_reset_tokens.insert_one(doc)
    
    # Get frontend URL from environment or use a default
    frontend_url = os.environ.get('FRONTEND_URL', 'http://localhost:3000')
    reset_link = f"{frontend_url}/reset-password?token={reset_token.token}"
    
    # Send password reset email
    reset_html = f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #8b5cf6;">Password Reset Request</h2>
            <p>Hi {user['name']},</p>
            <p>We received a request to reset your password for your Ved3dCreations account.</p>
            <p>Click the button below to reset your password:</p>
            <p style="margin: 30px 0;">
                <a href="{reset_link}" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px; display: inline-block;">Reset Password</a>
            </p>
            <p style="color: #666; font-size: 14px;">This link will expire in 1 hour.</p>
            <p style="color: #666; font-size: 14px;">If you didn't request this, please ignore this email.</p>
            <p style="margin-top: 30px; color: #666; font-size: 14px;">
                Need help? Contact us:<br>
                📧 ved3dcreations@gmail.com<br>
                📞 8553552031 / 9148452031
            </p>
        </div>
    </body>
    </html>
    """
    await send_email(email, "Reset Your Password - Ved3dCreations", reset_html)
    
    return {"message": "If the email exists, a password reset link has been sent"}

@api_router.post("/auth/verify-reset-token")
async def verify_reset_token(token_data: dict):
    token = token_data.get("token")
    if not token:
        raise HTTPException(status_code=400, detail="Token is required")
    
    reset_token_doc = await db.password_reset_tokens.find_one({"token": token}, {"_id": 0})
    if not reset_token_doc:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    
    if reset_token_doc.get("used"):
        raise HTTPException(status_code=400, detail="This reset link has already been used")
    
    # Check expiry
    expires_at = reset_token_doc["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset link has expired")
    
    return {"valid": True}

@api_router.post("/auth/reset-password")
async def reset_password(reset_data: dict):
    token = reset_data.get("token")
    new_password = reset_data.get("password")
    
    if not token or not new_password:
        raise HTTPException(status_code=400, detail="Token and password are required")
    
    reset_token_doc = await db.password_reset_tokens.find_one({"token": token}, {"_id": 0})
    if not reset_token_doc:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    
    if reset_token_doc.get("used"):
        raise HTTPException(status_code=400, detail="This reset link has already been used")
    
    # Check expiry
    expires_at = reset_token_doc["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="This reset link has expired")
    
    # Update user password
    hashed_password = hash_password(new_password)
    await db.users.update_one(
        {"id": reset_token_doc["user_id"]},
        {"$set": {"password": hashed_password}}
    )
    
    # Mark token as used
    await db.password_reset_tokens.update_one(
        {"token": token},
        {"$set": {"used": True}}
    )
    
    return {"message": "Password reset successfully"}

async def generate_sitemap():
    base_url = "https://ved3dcreations.com"
    
    # Core pages
    urls = [
        {"loc": f"{base_url}/", "priority": "1.0"},
        {"loc": f"{base_url}/products", "priority": "0.9"},
        {"loc": f"{base_url}/contact", "priority": "0.6"},
    ]
    
    # Product pages
    products = await db.products.find({}, {"slug": 1}).to_list(1000)
    for product in products:
        if product.get("slug"):
            urls.append({"loc": f"{base_url}/products/{product['slug']}", "priority": "0.8"})
            
    # Category filter pages
    categories = await db.categories.find({}, {"id": 1, "slug": 1}).to_list(100)
    for category in categories:
        if category.get("slug"):
            urls.append({"loc": f"{base_url}/products?category={category['slug']}", "priority": "0.7"})
        else:
            urls.append({"loc": f"{base_url}/products?category={category['id']}", "priority": "0.7"})
        
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml_content += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    
    for url in urls:
        xml_content += '  <url>\n'
        # Escape & for XML
        loc = url["loc"].replace("&", "&amp;")
        xml_content += f'    <loc>{loc}</loc>\n'
        xml_content += f'    <priority>{url["priority"]}</priority>\n'
        xml_content += '  </url>\n'
        
    xml_content += '</urlset>'
    
    try:
        sitemap_path = ROOT_DIR.parent / "frontend" / "public" / "sitemap.xml"
        with open(sitemap_path, "w") as f:
            f.write(xml_content)
        logger.info(f"Sitemap updated at {sitemap_path}")
    except Exception as e:
        logger.error(f"Error updating sitemap: {str(e)}")

app.include_router(api_router)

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

@app.on_event("startup")
async def startup_db():
    admin_email = "admin@3dstore.com"
    admin_exists = await db.users.find_one({"email": admin_email}, {"_id": 0})
    if not admin_exists:
        admin = User(
            email=admin_email,
            name="Admin",
            is_admin=True
        )
        doc = admin.model_dump()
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
                "order": 0
            },
            {
                "url": "https://images.unsplash.com/photo-1767498051839-c7fba864e657?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Nzd8MHwxfHNlYXJjaHwxfHxhcnRpc3RpYyUyMDNkJTIwcHJpbnRlZCUyMHZhc2UlMjBtb2Rlcm58ZW58MHx8fHwxNzY3ODk2MTAzfDA&ixlib=rb-4.1.0&q=85",
                "title": "Artistic Vase",
                "description": "Modern artistic 3D printed vase",
                "order": 1
            },
            {
                "url": "https://images.unsplash.com/photo-1678081624272-f41898308070?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDQ2NDN8MHwxfHNlYXJjaHwyfHxjdXRlJTIwM2QlMjBwcmludGVkJTIwa2V5Y2hhaW4lMjBjaGFyYWN0ZXJ8ZW58MHx8fHwxNzY3ODk2MTI4fDA&ixlib=rb-4.1.0&q=85",
                "title": "Cute Character",
                "description": "Adorable 3D printed keychain character",
                "order": 2
            },
            {
                "url": "https://images.unsplash.com/photo-1601220363009-f7e66d095649?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2Nzh8MHwxfHNlYXJjaHwxfHxtb2Rlcm4lMjAzZCUyMHByaW50ZWQlMjBwaG9uZSUyMHN0YW5kfGVufDB8fHx8MTc2Nzg5NjExMXww&ixlib=rb-4.1.0&q=85",
                "title": "Phone Stand",
                "description": "Functional and stylish 3D printed phone stand",
                "order": 3
            }
        ]
        for hero_data in default_heroes:
            hero = HeroImage(**hero_data)
            doc = hero.model_dump()
            doc["created_at"] = doc["created_at"].isoformat()
            await db.hero_images.insert_one(doc)
        logger.info("Default hero images created")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()


