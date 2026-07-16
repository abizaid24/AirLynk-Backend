"""Email delivery via console (dev), Resend, or SMTP. Used with BackgroundTasks."""
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from app.core.config import settings
from app.utils.logger import logger


class EmailService:
    @staticmethod
    def send_email(
        to: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
    ) -> bool:
        provider = settings.EMAIL_PROVIDER.lower()
        try:
            if provider == "resend" and settings.RESEND_API_KEY:
                return EmailService._send_resend(to, subject, html_body)
            if provider == "smtp":
                return EmailService._send_smtp(to, subject, html_body, text_body)
            # Default: console log (perfect for demos without email setup)
            logger.info(
                "EMAIL [%s] to=%s subject=%s\n%s",
                provider,
                to,
                subject,
                text_body or html_body[:500],
            )
            return True
        except Exception as e:
            logger.error("Failed to send email to %s: %s", to, e)
            return False

    @staticmethod
    def _send_resend(to: str, subject: str, html_body: str) -> bool:
        try:
            import httpx

            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.EMAIL_FROM,
                    "to": [to],
                    "subject": subject,
                    "html": html_body,
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.error("Resend error: %s", e)
            return False

    @staticmethod
    def _send_smtp(
        to: str, subject: str, html_body: str, text_body: Optional[str] = None
    ) -> bool:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = to
        if text_body:
            msg.attach(MIMEText(text_body, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            if settings.SMTP_TLS:
                server.starttls()
            if settings.SMTP_USER:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.EMAIL_FROM, [to], msg.as_string())
        return True

    # ---- templates ----

    @staticmethod
    def otp_email(to: str, otp: str, purpose: str = "verification") -> None:
        subject = f"AirLynk — Your {purpose.replace('_', ' ').title()} Code"
        html = f"""
        <div style="font-family:Arial,sans-serif;max-width:480px;margin:0 auto">
          <h2 style="color:#0B3D91">AirLynk</h2>
          <p>Your verification code is:</p>
          <p style="font-size:28px;font-weight:bold;letter-spacing:6px;color:#0B3D91">{otp}</p>
          <p>This code expires in {settings.OTP_EXPIRE_MINUTES} minutes.</p>
          <p style="color:#666;font-size:12px">If you did not request this, ignore this email.</p>
        </div>
        """
        EmailService.send_email(to, subject, html, f"Your code is {otp}")

    @staticmethod
    def booking_confirmation(to: str, order_ref: str, total: str, pnr: str) -> None:
        subject = f"AirLynk — Booking Confirmed ({order_ref})"
        html = f"""
        <div style="font-family:Arial,sans-serif;max-width:520px;margin:0 auto">
          <h2 style="color:#0B3D91">Booking Confirmed ✈</h2>
          <p>Thank you for flying with AirLynk.</p>
          <ul>
            <li><strong>Order:</strong> {order_ref}</li>
            <li><strong>PNR:</strong> {pnr}</li>
            <li><strong>Total:</strong> {total}</li>
          </ul>
          <p>Your e-ticket is available in the AirLynk app / API.</p>
        </div>
        """
        EmailService.send_email(to, subject, html)

    @staticmethod
    def price_alert_email(to: str, route: str, price: str, target: str) -> None:
        subject = f"AirLynk Price Drop — {route}"
        html = f"""
        <div style="font-family:Arial,sans-serif;max-width:480px;margin:0 auto">
          <h2 style="color:#0B3D91">Price Drop Alert 🔔</h2>
          <p>Great news! Fares on <strong>{route}</strong> dropped to <strong>{price}</strong>
          (your target was {target}).</p>
          <p><a href="{settings.FRONTEND_URL}">Book now on AirLynk</a></p>
        </div>
        """
        EmailService.send_email(to, subject, html)
