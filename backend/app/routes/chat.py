from fastapi import APIRouter, Depends, HTTPException, Body
from typing import List, Optional
from ..core.database import db
from ..models.schemas import ChatSession, ChatMessage
from ..core.security import get_current_user, get_admin_user
from ..services.ai import get_ai_response
from ..core.config import settings
from datetime import datetime, timezone
import uuid
import time
import logging

logger = logging.getLogger(__name__)

router = APIRouter()
_chat_rate_map = {}

def enforce_chat_rate_limit(user_id: str):
    now = time.time()
    window = settings.CHAT_RATE_LIMIT_WINDOW_SECONDS
    max_count = settings.CHAT_RATE_LIMIT_COUNT
    recent = _chat_rate_map.get(user_id, [])
    recent = [ts for ts in recent if now - ts < window]
    if len(recent) >= max_count:
        raise HTTPException(
            status_code=429,
            detail=f"Too many messages. Please wait {window} seconds and try again."
        )
    recent.append(now)
    _chat_rate_map[user_id] = recent

@router.post("/sessions", response_model=ChatSession)
async def create_session(user: dict = Depends(get_current_user)):
    # Get today's range in UTC
    now = datetime.now(timezone.utc)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Check if an active session already exists for this user TODAY
    existing_session = await db.chat_sessions.find_one({
        "user_id": user["id"],
        "status": "open",
        "created_at": {"$gte": start_of_day}
    })
    
    if existing_session:
        return existing_session

    # If there are older "open" sessions, close them
    await db.chat_sessions.update_many(
        {"user_id": user["id"], "status": "open", "created_at": {"$lt": start_of_day}},
        {"$set": {"status": "closed", "is_active": False}}
    )

    session_id = str(uuid.uuid4())
    session = ChatSession(
        id=session_id,
        user_id=user["id"],
        user_email=user["email"],
        user_name=user["name"],
        messages=[],
        created_at=now,
        updated_at=now
    )
    await db.chat_sessions.insert_one(session.model_dump())
    return session

@router.get("/sessions/me", response_model=Optional[ChatSession])
async def get_my_session(user: dict = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    
    session = await db.chat_sessions.find_one({
        "user_id": user["id"],
        "status": "open",
        "created_at": {"$gte": start_of_day}
    })
    return session

@router.get("/history", response_model=List[ChatSession])
async def get_my_history(user: dict = Depends(get_current_user)):
    history = await db.chat_sessions.find({
        "user_id": user["id"]
    }).sort("created_at", -1).to_list(100)
    return history

@router.get("/sessions/{session_id}", response_model=ChatSession)
async def get_session(session_id: str, user: dict = Depends(get_current_user)):
    query = {"id": session_id}
    if not user.get("is_admin"):
        query["user_id"] = user["id"]  # customers can only read their own chats
    session = await db.chat_sessions.find_one(query)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session

@router.post("/sessions/{session_id}/messages", response_model=ChatMessage)
async def send_message(session_id: str, message_data: dict = Body(...), user: dict = Depends(get_current_user)):
    session = await db.chat_sessions.find_one({"id": session_id, "user_id": user["id"]})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    message_text = (message_data.get("message") or "").strip()
    if not message_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    if len(message_text) > 1000:
        raise HTTPException(status_code=400, detail="Message is too long (max 1000 characters)")

    enforce_chat_rate_limit(user["id"])
    
    new_message = ChatMessage(
        sender="user",
        message=message_text,
        timestamp=datetime.now(timezone.utc)
    )
    
    await db.chat_sessions.update_one(
        {"id": session_id},
        {
            "$push": {"messages": new_message.model_dump()},
            "$set": {"updated_at": datetime.now(timezone.utc)}
        }
    )
    
    # Trigger AI response if it's a user message and AI is enabled
    if new_message.sender == "user":
        ai_start = time.perf_counter()
        # Get AI response
        ai_reply_text = await get_ai_response(session["messages"] + [new_message.model_dump()])
        ai_message = ChatMessage(
            sender="ai",
            message=ai_reply_text,
            timestamp=datetime.now(timezone.utc)
        )
        await db.chat_sessions.update_one(
            {"id": session_id},
            {
                "$push": {"messages": ai_message.model_dump()},
                "$set": {"updated_at": datetime.now(timezone.utc)}
            }
        )
        logger.info("chat.ai.reply session_id=%s user_id=%s latency_ms=%s", session_id, user["id"], int((time.perf_counter() - ai_start) * 1000))
        return ai_message

    return new_message

@router.get("/admin/sessions", response_model=List[ChatSession])
async def get_all_sessions(admin: dict = Depends(get_admin_user)):
    sessions = await db.chat_sessions.find().sort("updated_at", -1).to_list(100)
    return sessions

@router.post("/admin/sessions/{session_id}/reply", response_model=ChatMessage)
async def admin_reply(session_id: str, message_data: dict = Body(...), admin: dict = Depends(get_admin_user)):
    session = await db.chat_sessions.find_one({"id": session_id})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    message_text = (message_data.get("message") or "").strip()
    if not message_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    if len(message_text) > 1000:
        raise HTTPException(status_code=400, detail="Message is too long (max 1000 characters)")
    
    new_message = ChatMessage(
        sender="admin",
        message=message_text,
        timestamp=datetime.now(timezone.utc)
    )
    
    await db.chat_sessions.update_one(
        {"id": session_id},
        {
            "$push": {"messages": new_message.model_dump()},
            "$set": {"updated_at": datetime.now(timezone.utc), "status": "replied"}
        }
    )
    
    return new_message
