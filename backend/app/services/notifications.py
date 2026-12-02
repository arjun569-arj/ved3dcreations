"""Order-related emails. Every customer-supplied value is HTML-escaped via esc()."""
import os
import logging
from ..core.database import db
from .email import send_email, esc

logger = logging.getLogger(__name__)

CONTACT_FOOTER = """
<p style="margin-top: 30px; color: #666; font-size: 14px;">
    Questions? Contact us:<br>
    📧 ved3dcreations@gmail.com<br>
    📞 8553552031 / 9148452031
</p>
"""


def admin_emails():
    raw = os.environ.get("ADMIN_EMAILS", "ved3dcreations@gmail.com,arjun569@gmail.com")
    return [e.strip() for e in raw.split(",") if e.strip()]


def short_id(order: dict) -> str:
    return order["id"][:8].upper()


def _wrap(body: str) -> str:
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            {body}
        </div>
    </body>
    </html>
    """


def _address_html(addr: dict) -> str:
    addr = addr or {}
    return f"""
    <div style="background-color: #f0f9ff; padding: 20px; border-radius: 10px; margin: 20px 0;">
        <h3 style="margin-top: 0;">Shipping Address</h3>
        <p>
            {esc(addr.get('fullName', 'N/A'))}<br>
            {esc(addr.get('address', 'N/A'))}<br>
            {esc(addr.get('city', 'N/A'))}, {esc(addr.get('state', 'N/A'))} - {esc(addr.get('pincode', 'N/A'))}<br>
            Phone: {esc(addr.get('phone', 'N/A'))}
        </p>
    </div>
    """


async def _notes_html(order: dict) -> str:
    noted = [i for i in order.get("items", []) if i.get("note")]
    if not noted:
        return ""
    rows = []
    for item in noted:
        if item.get("design_id"):
            design = await db.custom_designs.find_one({"id": item["design_id"]}, {"_id": 0, "label": 1})
            name = f"Custom letter: {design['label']}" if design else "Custom letter"
        else:
            product = await db.products.find_one({"id": item.get("product_id")}, {"_id": 0, "name": 1})
            name = product.get("name") if product else "Product"
        rows.append(f"<p><strong>{esc(name)}:</strong> {esc(item.get('note'))}</p>")
    return f"""
    <div style="background-color: #fff4e5; padding: 20px; border-radius: 10px; margin: 20px 0; border: 1px solid #ffd599;">
        <h3 style="margin-top: 0; color: #b25e09;">⚠️ Customer Notes / Instructions</h3>
        {''.join(rows)}
    </div>
    """


def _custom_letters_html(order: dict) -> str:
    count = sum(1 for i in order.get("items", []) if i.get("design_id"))
    if not count:
        return ""
    return f"""
    <div style="background-color: #f5f3ff; padding: 16px 20px; border-radius: 10px; margin: 20px 0; border: 1px solid #ddd6fe;">
        <p style="margin: 0;"><strong>🖨️ {count} custom letter design{'s' if count > 1 else ''} to print.</strong>
        Download the print files from the order in the admin dashboard.</p>
    </div>
    """


def _details_html(order: dict) -> str:
    method = "Cash on Delivery" if order.get("payment_method") == "cod" else "Online (Razorpay)"
    credits = float(order.get("credits_used") or 0)
    credits_line = f"<p><strong>Credits Used:</strong> ₹{credits:.2f}</p>" if credits > 0 else ""
    if float(order.get("discount_amount") or 0) > 0:
        credits_line += f"<p><strong>Coupon {esc(order.get('coupon_code'))}:</strong> −₹{float(order['discount_amount']):.2f}</p>"
    return f"""
    <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
        <h3 style="margin-top: 0;">Order Details</h3>
        <p><strong>Order ID:</strong> {short_id(order)}</p>
        <p><strong>Total Amount:</strong> ₹{float(order['total_amount']):.2f}</p>
        {credits_line}
        <p><strong>Payment Method:</strong> {method}</p>
        <p><strong>Items:</strong> {len(order.get('items', []))} item(s)</p>
    </div>
    """


async def notify_order_confirmed(order: dict, user: dict):
    """Sent once an order is confirmed: COD at placement, online once payment is verified."""
    try:
        admin_html = _wrap(f"""
            <h2 style="color: #8b5cf6;">New Order Received! 💰</h2>
            <p>A new order has been placed by {esc(user.get('name'))} ({esc(user.get('email'))}).</p>
            {_details_html(order)}
            <p><strong>Payment Status:</strong> {esc(order.get('payment_status'))}</p>
            {_custom_letters_html(order)}
            {await _notes_html(order)}
            {_address_html(order.get('shipping_address'))}
            <p style="margin-top: 30px;">
                <a href="https://ved3dcreations.com/admin/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">View in Admin Dashboard</a>
            </p>
        """)
        for email in admin_emails():
            await send_email(email, f"New Order: {short_id(order)}", admin_html)
    except Exception as e:
        logger.error(f"Failed to send admin order notification: {e}")

    try:
        customer_html = _wrap(f"""
            <h2 style="color: #8b5cf6;">Order Confirmation 🎉</h2>
            <p>Hi {esc(user.get('name', 'Customer'))},</p>
            <p>Thank you for your order! We've received it and will process it shortly.</p>
            {_details_html(order)}
            {_address_html(order.get('shipping_address'))}
            <p>We'll send you another email when your order ships.</p>
            {CONTACT_FOOTER}
        """)
        await send_email(user["email"], f"Order Confirmation - Ved3dCreations #{short_id(order)}", customer_html)
    except Exception as e:
        logger.error(f"Failed to send customer order confirmation: {e}")


async def notify_payment_failed(order: dict, user: dict, reason: str):
    html = _wrap(f"""
        <h2 style="color: #ef4444;">Payment Failed ❌</h2>
        <p>Hi {esc(user.get('name', 'Customer'))},</p>
        <p>We noticed that your payment for order #{short_id(order)} was not completed.</p>
        <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
            <p><strong>Order ID:</strong> {short_id(order)}</p>
            <p><strong>Amount:</strong> ₹{float(order['total_amount']):.2f}</p>
            <p><strong>Reason:</strong> {esc(reason)}</p>
        </div>
        <p>Any credits used on this order have been returned to your account. You can place the order again any time.</p>
        <p style="margin-top: 30px;">
            <a href="https://ved3dcreations.com/products" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px;">Continue Shopping</a>
        </p>
        {CONTACT_FOOTER}
    """)
    await send_email(user["email"], f"Payment Failed - Ved3dCreations #{short_id(order)}", html)


async def notify_order_cancelled(order: dict, user: dict, refund_status: str = None, credits_refunded: float = 0):
    notes = []
    if refund_status == "refunded":
        notes.append("Your online payment has been refunded. It usually reaches your account within <strong>5-7 business days</strong>.")
    elif refund_status == "failed":
        notes.append("Your online payment will be refunded within <strong>5-7 business days</strong>. Our team has been notified.")
    if credits_refunded > 0:
        notes.append(f"₹{credits_refunded:.2f} in credits has been returned to your account.")
    refund_html = ""
    if notes:
        refund_html = f"""
        <div style="background-color: #fef2f2; padding: 20px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #ef4444;">
            <h3 style="margin-top: 0; color: #991b1b;">Refund Information</h3>
            {''.join(f'<p>{n}</p>' for n in notes)}
        </div>
        """
    html = _wrap(f"""
        <h2 style="color: #ef4444;">Order Cancelled ❌</h2>
        <p>Hi {esc(user.get('name', 'Customer'))},</p>
        <p>Your order has been cancelled.</p>
        <div style="background-color: #f5f5f5; padding: 20px; border-radius: 10px; margin: 20px 0;">
            <p><strong>Order ID:</strong> {short_id(order)}</p>
            <p><strong>Status:</strong> <span style="color: #ef4444; font-weight: bold;">CANCELLED</span></p>
        </div>
        {refund_html}
        {CONTACT_FOOTER}
    """)
    await send_email(user["email"], "Order Cancelled - Ved3dCreations", html)


async def notify_admins_refund_failed(order: dict, error: str):
    html = _wrap(f"""
        <h2 style="color: #ef4444;">Automatic refund failed ⚠️</h2>
        <p>The Razorpay refund for cancelled order <strong>{short_id(order)}</strong> could not be issued automatically.</p>
        <p><strong>Payment ID:</strong> {esc(order.get('razorpay_payment_id'))}</p>
        <p><strong>Amount:</strong> ₹{float(order['total_amount']):.2f}</p>
        <p><strong>Error:</strong> {esc(error)}</p>
        <p>Please issue the refund manually from the Razorpay dashboard.</p>
    """)
    for email in admin_emails():
        await send_email(email, f"Refund needed: order {short_id(order)}", html)


SITE = "https://www.ved3dcreations.com"


async def notify_review_request(order: dict, user: dict):
    items = order.get("items", [])
    names = [i.get("product_name") for i in items if i.get("product_name")]
    listed = "".join(f"<li>{esc(n)}</li>" for n in names[:6])
    has_products = any(i.get("product_id") for i in items)
    ask = (f'<a href="{SITE}/orders" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px; display: inline-block;">⭐ Rate your items</a>'
           if has_products else f'<a href="https://www.instagram.com/ved3dcreations/" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px; display: inline-block;">📸 Share a photo with us</a>')
    html = _wrap(f"""
        <h2 style="color: #8b5cf6;">How are you enjoying your order? 😊</h2>
        <p>Hi {esc(user.get('name', 'there'))},</p>
        <p>Your order #{short_id(order)} was delivered a couple of days ago. We'd love to hear what you think — it takes 30 seconds and really helps other customers choose.</p>
        {f"<ul>{listed}</ul>" if listed else ""}
        <p style="margin: 28px 0;">{ask}</p>
        <p>Love it? Tag us on Instagram <b>@ved3dcreations</b> — we feature our favourite photos.</p>
        {CONTACT_FOOTER}
    """)
    await send_email(user["email"], "How did we do? ⭐ Rate your Ved3D order", html)


async def notify_abandoned_cart(user: dict, items: list):
    rows = "".join(
        f"<tr><td style='padding:6px 0'>{esc(i.get('product_name') or 'Item')}</td>"
        f"<td style='padding:6px 0;text-align:right'>× {int(i.get('quantity', 1))}</td>"
        f"<td style='padding:6px 0;text-align:right'>₹{float(i.get('product_price') or 0) * int(i.get('quantity', 1)):.2f}</td></tr>"
        for i in items[:8]
    )
    html = _wrap(f"""
        <h2 style="color: #8b5cf6;">You left something behind 🛒</h2>
        <p>Hi {esc(user.get('name', 'there'))},</p>
        <p>Your cart is saved and waiting for you:</p>
        <table style="width:100%; border-collapse:collapse; margin: 12px 0 20px;">{rows}</table>
        <p style="margin: 28px 0;"><a href="{SITE}/cart" style="background-color: #8b5cf6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 25px; display: inline-block;">Complete my order</a></p>
        <p>Questions before you buy? Reply on WhatsApp: <a href="https://wa.me/918553552031">+91 85535 52031</a>.</p>
        <p style="color:#999; font-size:12px;">You're getting this one-time reminder because you left items in your cart at ved3dcreations.com.</p>
    """)
    await send_email(user["email"], "Your Ved3D cart is waiting 🛒", html)
