import mailtrap as mt
import logging
from ..core.config import settings

logger = logging.getLogger(__name__)

async def send_email(to_email: str, subject: str, html_content: str):
    """Send email using mailtrap"""
    try:
        mail = mt.Mail(
            sender=mt.Address(email="hello@ved3dcreations.com", name="Ved3dCreations"),
            to=[mt.Address(email=to_email)],
            subject=subject,
            html=html_content,
            category="Notification",
        )
        client = mt.MailtrapClient(token=settings.MAILTRAP_API_KEY)
        client.send(mail)
        logger.info(f"Email sent successfully to {to_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {str(e)}")
        return False
