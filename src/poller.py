"""
Email Polling Scheduler
Background task to poll for new emails via IMAP
"""
import asyncio
from datetime import datetime, timedelta
from typing import Optional
import structlog

from src.config import get_settings
from src.imap_client import IMAPClient
from src.events.publisher import event_publisher

logger = structlog.get_logger()
settings = get_settings()


class EmailPoller:
    """Poll email server for new messages"""
    
    def __init__(self):
        self.interval = settings.POLL_INTERVAL_SECONDS
        self.batch_size = settings.POLL_BATCH_SIZE
        self.running = False
        self.last_check: Optional[datetime] = None
        self.seen_message_ids: set = set()
    
    async def start(self):
        """Start polling loop"""
        self.running = True
        logger.info("poller.starting", interval=self.interval)
        
        # Initial poll
        await self.poll_once()
        
        # Polling loop
        while self.running:
            try:
                await asyncio.sleep(self.interval)
                if self.running:
                    await self.poll_once()
            except Exception as e:
                logger.error("poller.error", error=str(e))
    
    async def stop(self):
        """Stop polling"""
        self.running = False
        logger.info("poller.stopped")
    
    async def poll_once(self):
        """Perform single poll for new messages"""
        logger.debug("poller.polling")
        
        client = IMAPClient()
        try:
            # Calculate since time (look back 1 day on first run, since last check otherwise)
            if self.last_check:
                since = self.last_check.isoformat()
            else:
                since = (datetime.utcnow() - timedelta(days=1)).isoformat()
            
            # Fetch messages
            messages = await client.fetch_messages(
                folder="INBOX",
                limit=self.batch_size,
                since=since
            )
            
            new_messages = 0
            for msg in messages:
                msg_id = msg.get("message_id", "")
                
                # Skip already seen messages
                if msg_id in self.seen_message_ids:
                    continue
                
                self.seen_message_ids.add(msg_id)
                
                # Publish event
                await event_publisher.publish_message_received(
                    message_id=msg_id,
                    channel_type="email",
                    sender_id=msg.get("from", {}).get("email", ""),
                    sender_name=msg.get("from", {}).get("name", ""),
                    message_type="email",
                    content=msg.get("subject", ""),
                    raw_payload=msg
                )
                
                new_messages += 1
                logger.debug("poller.new_message", message_id=msg_id)
            
            self.last_check = datetime.utcnow()
            
            if new_messages > 0:
                logger.info("poller.found_messages", count=new_messages)
            
            # Cleanup old seen IDs to prevent memory bloat
            if len(self.seen_message_ids) > 10000:
                self.seen_message_ids = set(list(self.seen_message_ids)[-5000:])
                
        except Exception as e:
            logger.error("poller.fetch_error", error=str(e))
        finally:
            await client.close()
