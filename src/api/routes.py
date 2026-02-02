"""
Email Connector API Routes
"""
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Header, BackgroundTasks
from pydantic import BaseModel, Field, EmailStr

from src.config import get_settings
from src.smtp_client import SMTPClient
from src.imap_client import IMAPClient
from src.events.publisher import event_publisher

router = APIRouter()
settings = get_settings()


async def get_smtp_client():
    client = SMTPClient()
    try:
        yield client
    finally:
        await client.close()


async def get_imap_client():
    client = IMAPClient()
    try:
        yield client
    finally:
        await client.close()


# Request/Response schemas
class SendEmailRequest(BaseModel):
    to: List[EmailStr] = Field(..., description="Recipient email addresses")
    subject: str = Field(..., description="Email subject")
    body: str = Field(..., description="Email body (plain text)")
    cc: Optional[List[EmailStr]] = Field(default=None, description="CC recipients")
    bcc: Optional[List[EmailStr]] = Field(default=None, description="BCC recipients")
    reply_to: Optional[EmailStr] = Field(default=None, description="Reply-to address")


class SendHtmlEmailRequest(BaseModel):
    to: List[EmailStr] = Field(..., description="Recipient email addresses")
    subject: str = Field(..., description="Email subject")
    html_body: str = Field(..., description="Email body (HTML)")
    text_body: Optional[str] = Field(default=None, description="Plain text fallback")
    cc: Optional[List[EmailStr]] = Field(default=None, description="CC recipients")
    bcc: Optional[List[EmailStr]] = Field(default=None, description="BCC recipients")
    reply_to: Optional[EmailStr] = Field(default=None, description="Reply-to address")


class EmailResponse(BaseModel):
    message_id: str
    status: str
    recipients: List[str]


class FolderResponse(BaseModel):
    name: str
    delimiter: str
    flags: List[str]


class WebhookPayload(BaseModel):
    email: dict = Field(..., description="Email notification from Gmail/Microsoft")


# API Endpoints

@router.post("/send", response_model=EmailResponse)
async def send_email(
    request: SendEmailRequest,
    background_tasks: BackgroundTasks,
    client: SMTPClient = Depends(get_smtp_client)
):
    """Send a plain text email"""
    try:
        result = await client.send_email(
            to_addresses=request.to,
            subject=request.subject,
            body=request.body,
            cc_addresses=request.cc,
            bcc_addresses=request.bcc,
            reply_to=request.reply_to
        )
        
        background_tasks.add_task(
            event_publisher.publish_message_sent,
            message_id=result["message_id"],
            channel_type="email",
            recipient_id=",".join(request.to),
            message_type="text"
        )
        
        return EmailResponse(
            message_id=result["message_id"],
            status="sent",
            recipients=request.to
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/send-html", response_model=EmailResponse)
async def send_html_email(
    request: SendHtmlEmailRequest,
    background_tasks: BackgroundTasks,
    client: SMTPClient = Depends(get_smtp_client)
):
    """Send an HTML email"""
    try:
        result = await client.send_html_email(
            to_addresses=request.to,
            subject=request.subject,
            html_body=request.html_body,
            text_body=request.text_body,
            cc_addresses=request.cc,
            bcc_addresses=request.bcc,
            reply_to=request.reply_to
        )
        
        background_tasks.add_task(
            event_publisher.publish_message_sent,
            message_id=result["message_id"],
            channel_type="email",
            recipient_id=",".join(request.to),
            message_type="html"
        )
        
        return EmailResponse(
            message_id=result["message_id"],
            status="sent",
            recipients=request.to
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/folders", response_model=List[FolderResponse])
async def list_folders(
    client: IMAPClient = Depends(get_imap_client)
):
    """List email folders/mailboxes"""
    try:
        folders = await client.list_folders()
        return [
            FolderResponse(
                name=f[2],
                delimiter=f[1] or "/",
                flags=f[0]
            )
            for f in folders
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/messages")
async def list_messages(
    folder: str = "INBOX",
    limit: int = 50,
    since: Optional[str] = None,
    client: IMAPClient = Depends(get_imap_client)
):
    """List emails in a folder"""
    try:
        messages = await client.fetch_messages(
            folder=folder,
            limit=limit,
            since=since
        )
        return {
            "folder": folder,
            "messages": messages,
            "count": len(messages)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/messages/{message_id}")
async def get_message(
    message_id: str,
    folder: str = "INBOX",
    include_body: bool = True,
    client: IMAPClient = Depends(get_imap_client)
):
    """Get a specific email by ID"""
    try:
        message = await client.fetch_message(
            folder=folder,
            message_id=message_id,
            include_body=include_body
        )
        
        if not message:
            raise HTTPException(status_code=404, detail="Message not found")
        
        return message
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/webhook")
async def receive_webhook(
    payload: WebhookPayload,
    background_tasks: BackgroundTasks,
    x_webhook_signature: Optional[str] = Header(None)
):
    """Receive webhook notifications (Gmail/Microsoft push notifications)"""
    try:
        # Verify webhook signature if configured
        if settings.WEBHOOK_SECRET and x_webhook_signature:
            # Add signature verification logic here
            pass
        
        # Process webhook in background
        background_tasks.add_task(
            _process_webhook_payload,
            payload=payload.email
        )
        
        return {"status": "received"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


async def _process_webhook_payload(payload: dict):
    """Process webhook payload from email provider"""
    # Handle Gmail/Microsoft push notifications
    logger = structlog.get_logger()
    logger.info("webhook.received", provider=payload.get("provider"))
    
    # Trigger immediate poll
    from src.poller import EmailPoller
    poller = EmailPoller()
    await poller.poll_once()


@router.get("/status")
async def get_status(
    smtp_client: SMTPClient = Depends(get_smtp_client),
    imap_client: IMAPClient = Depends(get_imap_client)
):
    """Get email service status"""
    try:
        smtp_status = await smtp_client.check_connection()
        imap_status = await imap_client.check_connection()
        
        return {
            "service": settings.SERVICE_NAME,
            "smtp": {
                "status": "connected" if smtp_status else "disconnected",
                "host": settings.SMTP_HOST
            },
            "imap": {
                "status": "connected" if imap_status else "disconnected",
                "host": settings.IMAP_HOST
            }
        }
    except Exception as e:
        return {
            "service": settings.SERVICE_NAME,
            "status": "error",
            "error": str(e)
        }
