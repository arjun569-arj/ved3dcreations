import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent.parent.parent
env_path = ROOT_DIR / '.env'
load_dotenv(env_path, override=True)

class Settings:
    PROJECT_NAME: str = "Ved3D Creations"
    
    def __init__(self):
        # Never fall back to a predictable JWT secret.
        self.JWT_SECRET = os.environ.get('JWT_SECRET') or secrets.token_urlsafe(64)
        self.JWT_ALGORITHM = "HS256"
        self.JWT_EXPIRATION_HOURS = 24
        
        self.MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
        self.DB_NAME = os.environ.get('DB_NAME', 'test_database')
        
        self.CLOUDINARY_CLOUD_NAME = os.environ.get('CLOUDINARY_CLOUD_NAME')
        self.CLOUDINARY_API_KEY = os.environ.get('CLOUDINARY_API_KEY')
        self.CLOUDINARY_API_SECRET = os.environ.get('CLOUDINARY_API_SECRET')
        
        self.RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', 'rzp_test_dummy')
        self.RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', 'dummy_secret')
        
        self.MAILTRAP_API_KEY = os.environ.get('MAILTRAP_API_KEY')
        
        # Chat assistant: OpenRouter (free models). OPENAI_API_KEY is optional and only
        # used for OpenAI's free moderation endpoint as an extra input check.
        self.OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
        self.OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY')
        self.OPENROUTER_BASE_URL = os.environ.get('OPENROUTER_BASE_URL', 'https://openrouter.ai/api/v1')
        self.AI_REQUEST_TIMEOUT_SECONDS = int(os.environ.get('AI_REQUEST_TIMEOUT_SECONDS', '45'))
        self.AI_MAX_RETRIES = int(os.environ.get('AI_MAX_RETRIES', '1'))
        self.AI_MODEL = os.environ.get('AI_MODEL', 'nvidia/nemotron-3-ultra-550b-a55b:free')
        # Tried in order by OpenRouter when the main model is busy or rate-limited.
        self.AI_FALLBACK_MODELS = [m.strip() for m in os.environ.get(
            'AI_FALLBACK_MODELS', 'google/gemma-4-31b-it:free,openrouter/free').split(',') if m.strip()]
        self.AI_MAX_TURNS = int(os.environ.get('AI_MAX_TURNS', '6'))
        self.CHAT_RATE_LIMIT_COUNT = int(os.environ.get('CHAT_RATE_LIMIT_COUNT', '12'))
        self.CHAT_RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get('CHAT_RATE_LIMIT_WINDOW_SECONDS', '60'))
        self.RAG_TOP_K = int(os.environ.get('RAG_TOP_K', '8'))
        self.RAG_PRODUCT_LIMIT = int(os.environ.get('RAG_PRODUCT_LIMIT', '500'))
        self.RAG_CACHE_TTL_SECONDS = int(os.environ.get('RAG_CACHE_TTL_SECONDS', '300'))
        
        # CORS settings
        cors_origins = os.environ.get('CORS_ORIGINS', '')
        self.CORS_ORIGINS = [origin.strip() for origin in cors_origins.split(',')] if cors_origins else []
        self.ALLOWED_ORIGINS = [
            "https://www.ved3dcreations.com",
            "https://ved3dcreations.com",
            "https://api.ved3dcreations.com",
            "https://ved3dcreations.vercel.app",
            "https://lettercreation.ved3dcreations.com",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
        for origin in self.CORS_ORIGINS:
            if origin and origin not in self.ALLOWED_ORIGINS:
                self.ALLOWED_ORIGINS.append(origin)
        
        # Shared login cookie so other *.ved3dcreations.com sites (e.g. the
        # letter creation tool) can check that the visitor is logged in.
        self.SESSION_COOKIE_NAME = os.environ.get('SESSION_COOKIE_NAME', 'ved3d_session')
        self.SESSION_COOKIE_DOMAIN = os.environ.get('SESSION_COOKIE_DOMAIN', '.ved3dcreations.com') or None
        self.SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', 'true').lower() != 'false'

        # Custom letter designs (lettercreation.ved3dcreations.com)
        self.PUBLIC_API_URL = os.environ.get('PUBLIC_API_URL', 'https://api.ved3dcreations.com').rstrip('/')
        self.DESIGN_STORAGE_DIR = os.environ.get('DESIGN_STORAGE_DIR', str(ROOT_DIR / 'storage' / 'designs'))
        self.LETTER_PRICE_PER_GRAM = float(os.environ.get('LETTER_PRICE_PER_GRAM', '2.5'))
        # Printed weight ≈ 40% of solid weight at ~15% infill (same estimate the tool shows).
        self.LETTER_FILL_FACTOR = float(os.environ.get('LETTER_FILL_FACTOR', '0.4'))
        self.PLA_DENSITY_G_PER_CM3 = float(os.environ.get('PLA_DENSITY_G_PER_CM3', '1.24'))
        self.MAX_DESIGN_UPLOAD_MB = int(os.environ.get('MAX_DESIGN_UPLOAD_MB', '40'))

        # Sitemap settings
        # Canonical shop address (the bare domain redirects here)
        self.BASE_URL = os.environ.get('BASE_URL', 'https://www.ved3dcreations.com')
        
        # Rate limit settings
        self.RATE_LIMIT_MAX_REQUESTS = 10
        self.RATE_LIMIT_WINDOW_SECONDS = 60

settings = Settings()
