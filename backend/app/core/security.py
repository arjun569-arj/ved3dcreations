from datetime import datetime, timezone, timedelta
from typing import Optional
import jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, Response, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .config import settings
from .database import db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_token(user_id: str, email: str, is_admin: bool = False) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "user_id": user_id,
        "email": email,
        "is_admin": is_admin,
        "iat": int(now.timestamp()),
        "exp": now + timedelta(hours=settings.JWT_EXPIRATION_HOURS)
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

def set_session_cookie(response: Response, token: str):
    """Login cookie shared with *.ved3dcreations.com subdomains. HttpOnly so page
    scripts can't read it; the API itself still authenticates with the Bearer token."""
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.JWT_EXPIRATION_HOURS * 3600,
        domain=settings.SESSION_COOKIE_DOMAIN,
        path="/",
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )

def clear_session_cookie(response: Response):
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        domain=settings.SESSION_COOKIE_DOMAIN,
        path="/",
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )

def password_changed_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _token_predates_password_change(payload: dict, user: dict) -> bool:
    changed_at = user.get("password_changed_at")
    if not changed_at:
        return False
    try:
        changed_ts = int(datetime.fromisoformat(changed_at).timestamp())
    except (TypeError, ValueError):
        return False
    return int(payload.get("iat", 0)) < changed_ts

async def _user_from_payload(payload: dict):
    user_id = payload.get("user_id")
    if not user_id:
        return None
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "password": 0})
    if not user or _token_predates_password_change(payload, user):
        return None
    return user

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user = await _user_from_payload(payload)
        if not user:
            raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_optional_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False))):
    if not credentials:
        return None
    try:
        token = credentials.credentials
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return await _user_from_payload(payload)
    except jwt.InvalidTokenError:
        return None

def _allowed_origins() -> set:
    return set(settings.ALLOWED_ORIGINS)

async def get_user_from_bearer_or_cookie(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
):
    """Accepts the normal Bearer token, or the shared login cookie used by other
    *.ved3dcreations.com sites. Cookie requests must come from one of our own
    origins, so another website can't ride on a customer's cookie."""
    token = credentials.credentials if credentials else None
    if not token:
        token = request.cookies.get(settings.SESSION_COOKIE_NAME)
        if not token:
            raise HTTPException(status_code=401, detail="Not authenticated")
        if request.headers.get("origin") not in _allowed_origins():
            raise HTTPException(status_code=403, detail="Request origin not allowed")
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await _user_from_payload(payload)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    return user

async def get_admin_user(current_user: dict = Depends(get_current_user)):
    if not current_user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
