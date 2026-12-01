import asyncio
import html
import logging
import mailtrap as mt
from ..core.config import settings

logger = logging.getLogger(__name__)


def esc(value) -> str:
    """HTML-escape any user-controlled value before putting it in an email body."""
    return html.escape("" if value is None else str(value), quote=True)


def _clean_subject(subject: str) -> str:
    # Subjects are headers: strip newlines and cap length.
    return " ".join(str(subject).split())[:200]


def _send_sync(to_email: str, subject: str, html_content: str):
    mail = mt.Mail(
        sender=mt.Address(email="hello@ved3dcreations.com", name="Ved3dCreations"),
        to=[mt.Address(email=to_email)],
        subject=_clean_subject(subject),
        html=html_content,
        category="Notification",
    )
    client = mt.MailtrapClient(token=settings.MAILTRAP_API_KEY)
    client.send(mail)


async def send_email(to_email: str, subject: str, html_content: str):
    """Send email using Mailtrap without blocking the event loop."""
    try:
        await asyncio.to_thread(_send_sync, to_email, subject, html_content)
        logger.info(f"Email sent successfully to {to_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email to {to_email}: {str(e)}")
        return False
