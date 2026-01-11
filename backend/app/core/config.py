import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent.parent.parent
load_dotenv(ROOT_DIR / '.env')

class Settings:
    PROJECT_NAME: str = "Ved3D Creations"
    JWT_SECRET: str = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    
    MONGO_URL: str = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
    DB_NAME: str = os.environ.get('DB_NAME', 'test_database')
    
    CLOUDINARY_CLOUD_NAME: str = os.environ.get('CLOUDINARY_CLOUD_NAME')
    CLOUDINARY_API_KEY: str = os.environ.get('CLOUDINARY_API_KEY')
    CLOUDINARY_API_SECRET: str = os.environ.get('CLOUDINARY_API_SECRET')
    
    RAZORPAY_KEY_ID: str = os.environ.get('RAZORPAY_KEY_ID', 'rzp_test_dummy')
    RAZORPAY_KEY_SECRET: str = os.environ.get('RAZORPAY_KEY_SECRET', 'dummy_secret')
    
    MAILTRAP_API_KEY: str = os.environ.get('MAILTRAP_API_KEY')
    
    # Sitemap settings
    BASE_URL: str = os.environ.get('BASE_URL', 'https://ved3dcreations.com')
    
    # Rate limit settings
    RATE_LIMIT_MAX_REQUESTS: int = 10
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    
settings = Settings()
