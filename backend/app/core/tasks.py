import asyncio
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .database import db
from .config import settings
from ..services.email import send_email

logger = logging.getLogger(__name__)

async def generate_sitemap():
    base_url = settings.BASE_URL
    ROOT_DIR = Path(__file__).parent.parent.parent
    
    urls = [
        {"loc": f"{base_url}/", "priority": "1.0"},
        {"loc": f"{base_url}/products", "priority": "0.9"},
        {"loc": f"{base_url}/contact", "priority": "0.6"},
    ]
    
    products = await db.products.find({}, {"slug": 1}).to_list(1000)
    for product in products:
        if product.get("slug"):
            urls.append({"loc": f"{base_url}/products/{product['slug']}", "priority": "0.8"})
            
    categories = await db.categories.find({}, {"id": 1, "slug": 1}).to_list(100)
    for category in categories:
        if category.get("slug"):
            urls.append({"loc": f"{base_url}/products?category={category['slug']}", "priority": "0.7"})
        else:
            urls.append({"loc": f"{base_url}/products?category={category['id']}", "priority": "0.7"})
        
    xml_content = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml_content += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url in urls:
        xml_content += '  <url>\n'
        loc = url["loc"].replace("&", "&amp;")
        xml_content += f'    <loc>{loc}</loc>\n'
        xml_content += f'    <priority>{url["priority"]}</priority>\n'
        xml_content += '  </url>\n'
    xml_content += '</urlset>'
    
    try:
        sitemap_path = ROOT_DIR.parent / "frontend" / "public" / "sitemap.xml"
        sitemap_path.parent.mkdir(parents=True, exist_ok=True)
        with open(sitemap_path, "w") as f:
            f.write(xml_content)
        logger.info(f"Sitemap updated at {sitemap_path}")
    except Exception as e:
        logger.error(f"Error updating sitemap: {str(e)}")

async def cleanup_pending_orders():
    while True:
        try:
            time_threshold = datetime.now(timezone.utc) - timedelta(minutes=30)
            cursor = db.orders.find({
                "payment_status": "pending",
                "payment_method": "razorpay",
                "created_at": {"$lt": time_threshold.isoformat()}
            })
            
            async for order in cursor:
                logger.info(f"Marking stale order {order['id']} as payment failed")
                await db.orders.update_one({"id": order["id"]}, {"$set": {"payment_status": "payment failed"}})
                
                try:
                    user = await db.users.find_one({"id": order["user_id"]})
                    if user and user.get("email"):
                        failure_html = f"""
                        <html>
                        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                                <h2 style="color: #ef4444;">Payment Failed ❌</h2>
                                <p>Hi {user.get('name', 'Customer')},</p>
                                <p>We noticed that your payment for order #{order['id'][:8].upper()} was not completed.</p>
                                <p>Status: Automatically marked as failed due to inactivity.</p>
                                <p style="margin-top: 30px;">
                                    <a href="https://ved3dcreations.com/cart" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Go to Cart</a>
                                </p>
                            </div>
                        </body>
                        </html>
                        """
                        await send_email(user["email"], f"Payment Status Update - Ved3dCreations #{order['id'][:8].upper()}", failure_html)
                except Exception as e:
                    logger.error(f"Failed to send cleanup failure email: {str(e)}")
        except Exception as e:
            logger.error(f"Error in cleanup_pending_orders task: {str(e)}")
        await asyncio.sleep(15 * 60)
