"""
SMTP Client for sending emails
"""
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr, make_msgid
from typing import List, Optional, Dict, Any

from src.config import get_settings

settings = get_settings()


class SMTPError(Exception):
    """SMTP error"""
    def __init__(self, message: str, code: int = None):
        self.message = message
        self.code = code
        super().__init__(self.message)


class SMTPClient:
    """Async SMTP client"""
    
    def __init__(self):
        self.host = settings.SMTP_HOST
        self.port = settings.SMTP_PORT
        self.username = settings.SMTP_USERNAME
        self.password = settings.SMTP_PASSWORD
        self.use_tls = settings.SMTP_USE_TLS
        self.from_address = settings.SMTP_FROM_ADDRESS or self.username
        self.from_name = settings.SMTP_FROM_NAME
        self._client: Optional[aiosmtplib.SMTP] = None
    
    async def _get_client(self) -> aiosmtplib.SMTP:
        """Get or create SMTP client"""
        if self._client is None:
            self._client = aiosmtplib.SMTP(
                hostname=self.host,
                port=self.port,
                use_tls=self.use_tls
            )
            await self._client.connect()
            
            if not self.use_tls:
                await self._client.starttls()
            
            if self.username and self.password:
                await self._client.login(self.username, self.password)
        
        return self._client
    
    async def check_connection(self) -> bool:
        """Check SMTP connection"""
        try:
            client = await self._get_client()
            await client.noop()
            return True
        except Exception:
            return False
    
    async def send_email(
        self,
        to_addresses: List[str],
        subject: str,
        body: str,
        cc_addresses: Optional[List[str]] = None,
        bcc_addresses: Optional[List[str]] = None,
        reply_to: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send plain text email"""
        msg = MIMEText(body, "plain", "utf-8")
        
        return await self._send_message(
            msg=msg,
            to_addresses=to_addresses,
            subject=subject,
            cc_addresses=cc_addresses,
            bcc_addresses=bcc_addresses,
            reply_to=reply_to
        )
    
    async def send_html_email(
        self,
        to_addresses: List[str],
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
        cc_addresses: Optional[List[str]] = None,
        bcc_addresses: Optional[List[str]] = None,
        reply_to: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send HTML email with optional plain text fallback"""
        if text_body:
            # Multipart: plain + html
            msg = MIMEMultipart("alternative")
            msg.attach(MIMEText(text_body, "plain", "utf-8"))
            msg.attach(MIMEText(html_body, "html", "utf-8"))
        else:
            # HTML only
            msg = MIMEText(html_body, "html", "utf-8")
        
        return await self._send_message(
            msg=msg,
            to_addresses=to_addresses,
            subject=subject,
            cc_addresses=cc_addresses,
            bcc_addresses=bcc_addresses,
            reply_to=reply_to
        )
    
    async def _send_message(
        self,
        msg: MIMEText,
        to_addresses: List[str],
        subject: str,
        cc_addresses: Optional[List[str]] = None,
        bcc_addresses: Optional[List[str]] = None,
        reply_to: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send email message"""
        # Set headers
        msg["Subject"] = subject
        msg["From"] = formataddr((self.from_name, self.from_address))
        msg["To"] = ", ".join(to_addresses)
        msg["Message-ID"] = make_msgid(domain=self.from_address.split("@")[1])
        
        if cc_addresses:
            msg["Cc"] = ", ".join(cc_addresses)
        if reply_to:
            msg["Reply-To"] = reply_to
        
        # Combine all recipients
        all_recipients = to_addresses.copy()
        if cc_addresses:
            all_recipients.extend(cc_addresses)
        if bcc_addresses:
            all_recipients.extend(bcc_addresses)
        
        # Send
        try:
            client = await self._get_client()
            await client.send_message(
                msg,
                sender=self.from_address,
                recipients=all_recipients
            )
            
            return {
                "message_id": msg["Message-ID"],
                "status": "sent",
                "recipients": all_recipients
            }
            
        except aiosmtplib.SMTPException as e:
            raise SMTPError(str(e))
    
    async def close(self):
        """Close SMTP connection"""
        if self._client:
            await self._client.quit()
            self._client = None
