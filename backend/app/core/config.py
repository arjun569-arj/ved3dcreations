import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent.parent.parent
env_path = ROOT_DIR / '.env'
loaded = load_dotenv(env_path, override=True)
print(f"DEBUG: Loading .env from {env_path}, success: {loaded}")
print(f"DEBUG: RAZORPAY_KEY_ID from env: {os.environ.get('RAZORPAY_KEY_ID')}")

class Settings:
    PROJECT_NAME: str = "Ved3D Creations"
    
    def __init__(self):
        self.JWT_SECRET = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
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
        
        self.OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
        
        # CORS settings
        cors_origins = os.environ.get('CORS_ORIGINS', '')
        self.CORS_ORIGINS = [origin.strip() for origin in cors_origins.split(',')] if cors_origins else []
        
        # Sitemap settings
        self.BASE_URL = os.environ.get('BASE_URL', 'https://ved3dcreations.com')
        
        # Rate limit settings
        self.RATE_LIMIT_MAX_REQUESTS = 10
        self.RATE_LIMIT_WINDOW_SECONDS = 60

settings = Settings()
