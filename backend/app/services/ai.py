from openai import AsyncOpenAI
from ..core.config import settings
from ..core.database import db
import logging
import time

logger = logging.getLogger(__name__)

# Cache for product list
_product_cache = {
    "data": None,
    "last_updated": 0
}
CACHE_TTL = 3600  # 1 hour

client = None
if settings.OPENAI_API_KEY:
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

async def get_ai_response(messages, context=""):
    if not client:
        return "AI service is not configured. Please contact admin."
    
    try:
        # Fetch products for context with caching
        current_time = time.time()
        if not _product_cache["data"] or (current_time - _product_cache["last_updated"]) > CACHE_TTL:
            products = await db.products.find({}, {"name": 1, "slug": 1, "price": 1, "description": 1}).to_list(100)
            _product_cache["data"] = "\n".join([f"- {p['name']} (₹{p['price']}): {p['slug']}" for p in products])
            _product_cache["last_updated"] = current_time
        
        product_list = _product_cache["data"]

        system_prompt = f"""You are a helpful assistant for Ved3D Creations, a 3D printing store. 
        STRICTLY answer user queries ONLY about Ved3D Creations website, our products, orders, and 3D printing services.
        If a user asks about anything unrelated to this website or 3D printing, politely inform them that you can only assist with website-related queries.
        
        How users can use this bot:
        1. Ask about our 3D printed products (e.g., "What dragons do you have?")
        2. Inquire about custom 3D printing orders.
        3. Check order status or general website features.
        
        If you cannot resolve a query or if the user needs human assistance, advise them to leave their query here and mention that an admin will get back to them soon.
        
        Be concise and professional.
        
        Available Products:
        {product_list}

        IMPORTANT: If you recommend or mention a specific product, ALWAYS include its slug in double brackets like [[product-slug]] so the user can easily view it.
        Example: "Check out our [[articulated-dragon]]!"

        {context}
        """
        
        formatted_messages = [{"role": "system", "content": system_prompt}]
        for msg in messages[-5:]: # Keep last 5 messages for context
            role = "assistant" if msg["sender"] in ["admin", "ai"] else "user"
            formatted_messages.append({"role": role, "content": msg["message"]})
            
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=formatted_messages,
            max_tokens=500
        )
        
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"Error getting AI response: {e}")
        return "I'm sorry, I'm having trouble processing your request right now."
