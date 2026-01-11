from fastapi import APIRouter, HTTPException, Depends, status
from ..models.schemas import UserRegister, UserLogin, User
from ..core.security import hash_password, verify_password, create_token, get_current_user
from ..core.database import db
from ..services.email import send_email

router = APIRouter()

@router.post("/register")
async def register(user_data: UserRegister):
    email_lower = user_data.email.lower()
    existing = await db.users.find_one({"email": email_lower})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    new_user = {
        "id": str(uuid.uuid4()),
        "email": email_lower,
        "name": user_data.name,
        "is_admin": False,
        "password": hash_password(user_data.password),
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.users.insert_one(new_user)
    
    # Send welcome email (async)
    # asyncio.create_task(send_email(...))
    
    return {"message": "User registered successfully"}

@router.post("/login")
async def login(credentials: UserLogin):
    user = await db.users.find_one({"email": credentials.email.lower()})
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    token = create_token(user["id"], user["email"], user.get("is_admin", False))
    
    return {
        "token": token,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "is_admin": user.get("is_admin", False)
        }
    }

@router.get("/profile")
async def get_profile(current_user: dict = Depends(get_current_user)):
    return current_user
