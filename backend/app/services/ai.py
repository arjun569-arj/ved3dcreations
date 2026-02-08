from openai import AsyncOpenAI
from ..core.config import settings
from ..services.rag import build_retrieved_context
import logging
import asyncio

logger = logging.getLogger(__name__)

client = None
if settings.OPENAI_API_KEY:
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


def _is_auth_error(error: Exception) -> bool:
    text = str(error).lower()
    return "invalid_api_key" in text or "incorrect api key" in text or "401" in text


def _sanitize_error(error: Exception) -> str:
    text = str(error)
    # Avoid leaking key-like strings in logs.
    if "sk-" in text:
        return "OpenAI authentication error"
    return text

async def get_ai_response(messages, context=""):
    if not client:
        return "AI service is not configured. Please contact admin."
    
    try:
        user_messages = [m for m in messages if m.get("sender") == "user" and m.get("message")]
        latest_user_message = user_messages[-1]["message"] if user_messages else ""
        if latest_user_message:
            try:
                moderation = await asyncio.wait_for(
                    client.moderations.create(
                        model="omni-moderation-latest",
                        input=latest_user_message
                    ),
                    timeout=settings.AI_REQUEST_TIMEOUT_SECONDS
                )
                flagged = bool(moderation.results and moderation.results[0].flagged)
                if flagged:
                    logger.info("ai.moderation.blocked")
                    return "I can’t help with that request. Please ask about Ved3D products, services, or your order."
            except Exception as mod_error:
                # Fail-open here to avoid taking chat down if moderation API has transient issues.
                if _is_auth_error(mod_error):
                    logger.error("ai.moderation.auth_error")
                    return "AI is currently unavailable due to API authentication settings. Please contact admin."
                logger.warning(f"ai.moderation.error: {_sanitize_error(mod_error)}")

        rag_context, rag_meta = await build_retrieved_context(latest_user_message)
        logger.info(
            "ai.rag.context query_tokens=%s matched_docs=%s total_docs=%s",
            rag_meta.get("query_tokens"),
            rag_meta.get("matched_docs"),
            rag_meta.get("total_docs"),
        )

        system_prompt = f"""You are a helpful assistant for Ved3D Creations, a 3D printing store. 
        STRICTLY answer user queries ONLY about Ved3D Creations website, our products, orders, and 3D printing services.
        If a user asks about anything unrelated to this website or 3D printing, politely inform them that you can only assist with website-related queries.
        
        How users can use this bot:
        1. Ask about our 3D printed products (e.g., "What dragons do you have?")
        2. Inquire about custom 3D printing orders.
        3. Check order status or general website features.
        
        If you cannot resolve a query or if the user needs human assistance, advise them to leave their query here and mention that an admin will get back to them soon.
        
        Be concise and professional.

        IMPORTANT: If you recommend or mention a specific product, ALWAYS include its slug in double brackets like [[product-slug]] so the user can easily view it.
        Example: "Check out our [[articulated-dragon]]!"

        IMPORTANT REFERRAL POLICY:
        - The referrer earns 5% credits when referred users complete eligible orders.
        - Referred users do NOT earn 5% credits on their own purchases.
        - Credits can be used for purchases, and encashment can be requested at 1000 credits.

        Retrieved Context:
        {rag_context}

        {context}
        """
        
        formatted_messages = [{"role": "system", "content": system_prompt}]
        for msg in messages[-settings.AI_MAX_TURNS:]:
            role = "assistant" if msg["sender"] in ["admin", "ai"] else "user"
            formatted_messages.append({"role": role, "content": msg["message"]})
            
        max_attempts = max(1, settings.AI_MAX_RETRIES + 1)
        last_error = None
        start_time = asyncio.get_running_loop().time()

        for attempt in range(1, max_attempts + 1):
            try:
                response = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=settings.AI_MODEL,
                        messages=formatted_messages,
                        max_tokens=500
                    ),
                    timeout=settings.AI_REQUEST_TIMEOUT_SECONDS
                )

                latency_ms = int((asyncio.get_running_loop().time() - start_time) * 1000)
                usage = getattr(response, "usage", None)
                prompt_tokens = getattr(usage, "prompt_tokens", None) if usage else None
                completion_tokens = getattr(usage, "completion_tokens", None) if usage else None
                total_tokens = getattr(usage, "total_tokens", None) if usage else None
                logger.info(
                    "ai.chat.success latency_ms=%s attempt=%s prompt_tokens=%s completion_tokens=%s total_tokens=%s",
                    latency_ms,
                    attempt,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens
                )
                return response.choices[0].message.content
            except Exception as attempt_error:
                last_error = attempt_error
                if _is_auth_error(attempt_error):
                    logger.error("ai.chat.auth_error")
                    return "AI is currently unavailable due to API authentication settings. Please contact admin."
                logger.warning(f"ai.chat.retry attempt={attempt}/{max_attempts} error={_sanitize_error(attempt_error)}")
                if attempt < max_attempts:
                    await asyncio.sleep(0.4 * attempt)

        logger.error(f"ai.chat.failed error={_sanitize_error(last_error) if last_error else 'unknown'}")
        return "I'm sorry, I'm having trouble processing your request right now."
    except Exception as e:
        logger.error(f"Error getting AI response: {_sanitize_error(e)}")
        return "I'm sorry, I'm having trouble processing your request right now."
