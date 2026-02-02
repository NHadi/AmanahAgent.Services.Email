"""
Email Connector Service - FastAPI Application

This service handles email communication:
- SMTP for sending emails
- IMAP for receiving emails
- Email parsing and attachment handling
- Background polling scheduler
- Connection to Omnichannel Gateway via events
"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import structlog

from src.config import get_settings
from src.api.routes import router
from src.events.publisher import event_publisher
from src.events.consumer import event_consumer
from src.poller import EmailPoller

settings = get_settings()

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info(
        "service.starting",
        service=settings.SERVICE_NAME,
        version=settings.SERVICE_VERSION
    )
    
    # Initialize event publisher
    try:
        await event_publisher.initialize()
        logger.info("event_publisher.initialized")
    except Exception as e:
        logger.error("event_publisher.init_failed", error=str(e))
    
    # Initialize event consumer
    try:
        await event_consumer.initialize()
        logger.info("event_consumer.initialized")
    except Exception as e:
        logger.error("event_consumer.init_failed", error=str(e))
    
    # Start email poller if IMAP is configured
    poller = EmailPoller()
    poller_task = None
    if settings.IMAP_USERNAME and settings.IMAP_PASSWORD:
        try:
            poller_task = asyncio.create_task(poller.start())
            logger.info("poller.started")
        except Exception as e:
            logger.error("poller.start_failed", error=str(e))
    
    logger.info("service.started", port=settings.PORT)
    
    yield
    
    # Shutdown
    logger.info("service.shutting_down")
    
    if poller_task:
        await poller.stop()
        poller_task.cancel()
        try:
            await poller_task
        except asyncio.CancelledError:
            pass
    
    try:
        await event_consumer.close()
        logger.info("event_consumer.closed")
    except Exception as e:
        logger.error("event_consumer.close_error", error=str(e))
    
    try:
        await event_publisher.close()
        logger.info("event_publisher.closed")
    except Exception as e:
        logger.error("event_publisher.close_error", error=str(e))
    
    logger.info("service.stopped")


# Create FastAPI application
app = FastAPI(
    title="Email Connector Service",
    description="""
    Email Connector Service for Amanah Agent AI Platform.
    
    This service provides:
    - **Sending**: Send emails via SMTP (plain text and HTML)
    - **Receiving**: Poll emails via IMAP
    - **Parsing**: Parse email content and attachments
    - **Events**: Publish message.received, message.sent, connection.status events
    """,
    version=settings.SERVICE_VERSION,
    docs_url="/docs" if not settings.DEBUG else None,
    redoc_url="/redoc" if not settings.DEBUG else None,
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(router, prefix="/api/v1")


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "status": "running",
        "documentation": "/docs"
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    from datetime import datetime
    return {
        "status": "healthy",
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "timestamp": datetime.utcnow().isoformat()
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "src.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG
    )
