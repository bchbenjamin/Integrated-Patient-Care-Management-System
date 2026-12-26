import logging
from html import escape

logger = logging.getLogger(__name__)


def send_email(to_address: str, subject: str, html_body: str):
    """Development-only mail stub; never log patient data or one-time tokens."""
    logger.info("Mock email generated; external delivery is disabled.")
    return False


def send_doctor_invite_email(email: str, name: str, reset_token: str):
    reset_link = escape(f"http://localhost:8000/reset-password?token={reset_token}", quote=True)
    safe_name = escape(name or "")
    html_content = f"""
    <div style="font-family: 'Georgia', serif; background-color: #fffefc; padding: 40px; color: #0f3e17; max-width: 600px; margin: 0 auto; border: 1px solid #efeeeb; border-radius: 14px;">
        <h2 style="font-weight: 300; font-size: 28px; margin-bottom: 24px;">Welcome to Ease Health, Dr. {safe_name}</h2>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">
            You have been added to the Ease Health platform. We are delighted to have you join our team of healthcare professionals.
        </p>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">
            To access your Doctor Portal and begin managing your appointments, please set up your account password by clicking the link below:
        </p>
        <div style="text-align: center; margin: 40px 0;">
            <a href="{reset_link}" style="display: inline-block; padding: 14px 28px; background-color: #0f3e17; color: #fffefc; text-decoration: none; border-radius: 8px; font-family: 'Arial', sans-serif; font-weight: bold; letter-spacing: 0.5px;">Setup Your Account</a>
        </div>
        <p style="font-family: 'Arial', sans-serif; font-size: 14px; color: #666; margin-top: 40px; border-top: 1px solid #efeeeb; padding-top: 20px;">
            This is a one-time link. If you did not expect this invitation, please ignore this email.
        </p>
    </div>
    """
    send_email(email, "Welcome to Ease Health - Action Required", html_content)


def send_medicine_purchase_email(email: str, name: str, medicine_summary: str):
    safe_name = escape(name or "")
    safe_summary = escape(medicine_summary or "")
    html_content = f"""
    <div style="font-family: 'Georgia', serif; background-color: #fffefc; padding: 40px; color: #0f3e17; max-width: 600px; margin: 0 auto; border: 1px solid #efeeeb; border-radius: 14px;">
        <h2 style="font-weight: 300; font-size: 28px; margin-bottom: 24px;">Order Reserved, {safe_name}</h2>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">
            Your pharmacy order has been successfully reserved. 
        </p>
        <div style="background-color: #e1f4df; padding: 20px; border-radius: 8px; margin: 24px 0; font-family: 'Arial', sans-serif;">
            <h4 style="margin-top: 0; color: #0f3e17;">Order Summary</h4>
            <p style="margin: 0; color: #333; white-space: pre-line;">{safe_summary}</p>
        </div>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">
            Please visit the Ease Health physical store within the next 48 hours to complete your payment and collect your medicines.
        </p>
    </div>
    """
    send_email(email, "Your Ease Health Pharmacy Order", html_content)


def send_medicine_collected_email(email: str, name: str):
    safe_name = escape(name or "")
    html_content = f"""
    <div style="font-family: 'Georgia', serif; background-color: #fffefc; padding: 40px; color: #0f3e17; max-width: 600px; margin: 0 auto; border: 1px solid #efeeeb; border-radius: 14px;">
        <h2 style="font-weight: 300; font-size: 28px; margin-bottom: 24px;">Order Collected</h2>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">Hi {safe_name},</p>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">
            This is a confirmation that your recent pharmacy order has been marked as collected and paid for at our physical store.
        </p>
        <p style="font-family: 'Arial', sans-serif; font-size: 16px; line-height: 1.6; color: #333;">
            We hope you feel better soon! If you have any questions regarding your medications, feel free to use the Ease Health AI assistant.
        </p>
    </div>
    """
    send_email(email, "Ease Health Pharmacy Order Collected", html_content)
