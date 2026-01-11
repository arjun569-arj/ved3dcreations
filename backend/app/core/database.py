from motor.motor_asyncio import AsyncIOMotorClient
import certifi
from .config import settings

mongo_url = settings.MONGO_URL

if "mongodb+srv" in mongo_url:
    client = AsyncIOMotorClient(mongo_url, tlsCAFile=certifi.where())
else:
    client = AsyncIOMotorClient(mongo_url)

db = client[settings.DB_NAME]

async def get_db():
    return db
