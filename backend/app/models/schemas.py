from pydantic import BaseModel, Field, ConfigDict, EmailStr, field_validator, model_validator
from typing import List, Optional, Dict, Literal
from datetime import datetime, timezone, timedelta
import uuid

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=100)
    referral_code: Optional[str] = Field(default=None, max_length=32)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name is required")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        has_alpha = any(ch.isalpha() for ch in value)
        has_digit = any(ch.isdigit() for ch in value)
        if not (has_alpha and has_digit):
            raise ValueError("Password must contain letters and numbers")
        return value

class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[EmailStr] = None
    address: Optional[Dict[str, Optional[str]]] = None
    photo_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "email", mode="before")
    @classmethod
    def blank_means_unchanged(cls, value):
        # The profile form sends "" for untouched fields; don't wipe name/email with it.
        if isinstance(value, str) and not value.strip():
            return None
        return value

class AdminChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, value: str) -> str:
        has_alpha = any(ch.isalpha() for ch in value)
        has_digit = any(ch.isdigit() for ch in value)
        if not (has_alpha and has_digit):
            raise ValueError("Password must contain letters and numbers")
        return value

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    name: str
    is_admin: bool = False
    recently_viewed: List[str] = []
    referral_code: str = Field(default_factory=lambda: str(uuid.uuid4())[:8].upper())
    referred_by: Optional[str] = None
    credits: float = 0.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Referral(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    referrer_id: str
    referred_email: EmailStr
    status: str = "pending"  # "pending", "registered", "completed" (purchased)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class EncashmentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    user_name: str
    user_email: str
    amount: float
    status: str = "pending"  # "pending", "approved", "rejected"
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
    views: int = 0

MAX_ITEM_QUANTITY = 100

class CartItem(BaseModel):
    # Either a catalogue product or a custom letter design from the letter tool.
    product_id: Optional[str] = Field(default=None, min_length=1, max_length=64)
    design_id: Optional[str] = Field(default=None, min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=MAX_ITEM_QUANTITY)
    color: Optional[str] = Field(default=None, max_length=50)
    note: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def exactly_one_target(self):
        if bool(self.product_id) == bool(self.design_id):
            raise ValueError("Each item needs either a product or a design")
        return self


class CartQuantityUpdate(CartItem):
    # 0 removes the item from the cart
    quantity: int = Field(ge=0, le=MAX_ITEM_QUANTITY)


class ShippingAddress(BaseModel):
    model_config = ConfigDict(extra="ignore")
    fullName: str = Field(min_length=1, max_length=100)
    address: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(default="", max_length=100)
    pincode: str = Field(min_length=1, max_length=12)
    phone: str = Field(min_length=1, max_length=20)

class Cart(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[CartItem] = []
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: List[CartItem] = Field(min_length=1, max_length=50)
    payment_method: Literal["cod", "razorpay"]
    # Client-sent total is ignored; the server always recalculates it.
    total_amount: Optional[float] = None
    shipping_address: ShippingAddress
    credits_used: float = Field(default=0.0, ge=0)
    referral_code_used: Optional[str] = Field(default=None, max_length=32)
    coupon_code: Optional[str] = Field(default=None, max_length=32)


class CouponValidateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: str = Field(min_length=1, max_length=32)
    items: List[CartItem] = Field(min_length=1, max_length=50)


class CouponIn(BaseModel):
    """Admin create/update payload."""
    model_config = ConfigDict(extra="ignore")
    code: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    description: str = Field(default="", max_length=200)
    kind: Literal["percent", "flat"]
    value: float = Field(gt=0)
    min_order: float = Field(default=0, ge=0)
    max_discount: Optional[float] = Field(default=None, gt=0)
    first_order_only: bool = False
    per_user_limit: int = Field(default=1, ge=1, le=100)
    usage_limit: Optional[int] = Field(default=None, ge=1)
    expires_at: Optional[str] = None  # ISO date/datetime, e.g. 2026-12-31
    active: bool = True

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def sane_percent(self):
        if self.kind == "percent" and self.value > 90:
            raise ValueError("Percentage discount can be at most 90%")
        return self


class RazorpayOrderRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    order_id: Optional[str] = None


class PaymentUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    payment_status: Literal["paid", "payment failed"]
    razorpay_payment_id: Optional[str] = Field(default=None, max_length=64)
    razorpay_order_id: Optional[str] = Field(default=None, max_length=64)
    razorpay_signature: Optional[str] = Field(default=None, max_length=256)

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
    credits_used: float = 0.0
    credits_refunded: bool = False
    subtotal: Optional[float] = None
    shipping_fee: Optional[float] = None
    coupon_code: Optional[str] = None
    discount_amount: float = 0.0
    referral_code_used: Optional[str] = None
    referral_reward_processed: bool = False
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
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=5000)


class SubscribeRequest(BaseModel):
    email: EmailStr


class ReferralSendRequest(BaseModel):
    email: EmailStr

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
    comment: str = Field(max_length=2000)

class Review(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    product_id: str
    user_id: str
    user_name: str
    rating: int
    comment: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StoreSettings(BaseModel):
    razorpay_enabled: bool = True
    announcement_message: Optional[str] = ""
    announcement_enabled: bool = False
    referral_enabled: bool = True

class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    sender: str  # "user", "admin", or "ai"
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ChatSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: Optional[str] = None  # None for anonymous users
    user_email: Optional[str] = None
    user_name: Optional[str] = None
    messages: List[ChatMessage] = []
    status: str = "open"  # "open", "closed"
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
