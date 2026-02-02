"""
Event Consumer for Email Connector
"""
import json
from typing import Optional, Dict, Any

import aio_pika
import structlog

from src.config import get_settings
from src.smtp_client import SMTPClient

logger = structlog.get_logger()
settings = get_settings()


class EventConsumer:
    """Consumes events from RabbitMQ"""
    
    def __init__(self):
        self._connection: Optional[aio_pika.RobustConnection] = None
        self._channel: Optional[aio_pika.Channel] = None
        self._queue: Optional[aio_pika.Queue] = None
        self.client: Optional[SMTPClient] = None
    
    async def initialize(self) -> None:
        """Initialize connection and start consuming"""
        try:
            self._connection = await aio_pika.connect_robust(
                settings.RABBITMQ_URL,
                retry=True,
                retry_delay=5
            )
            self._channel = await self._connection.channel()
            
            exchange = await self._channel.declare_exchange(
                "channel_commands",
                aio_pika.ExchangeType.TOPIC,
                durable=True
            )
            
            self._queue = await self._channel.declare_queue(
                "email_connector",
                durable=True
            )
            
            await self._queue.bind(exchange, routing_key="commands.email.*")
            await self._queue.bind(exchange, routing_key="commands.broadcast")
            
            self.client = SMTPClient()
            await self._queue.consume(self._on_message)
            
            logger.info("event_consumer.initialized")
        except Exception as e:
            logger.error("event_consumer.init_failed", error=str(e))
    
    async def close(self) -> None:
        """Close connection"""
        if self.client:
            await self.client.close()
        if self._connection:
            await self._connection.close()
            logger.info("event_consumer.closed")
    
    async def _on_message(self, message: aio_pika.IncomingMessage):
        """Handle incoming message"""
        async with message.process():
            try:
                body = json.loads(message.body.decode())
                event_type = body.get("type")
                payload = body.get("payload", {})
                
                logger.debug("event_received", event_type=event_type)
                
                if event_type == "commands.email.send":
                    await self._handle_send_command(payload)
                elif event_type == "commands.email.send_html":
                    await self._handle_send_html_command(payload)
                    
            except Exception as e:
                logger.error("event_processing_error", error=str(e))
    
    async def _handle_send_command(self, payload: Dict[str, Any]):
        """Handle send email command"""
        try:
            await self.client.send_email(
                to_addresses=payload.get("to", []),
                subject=payload.get("subject", ""),
                body=payload.get("body", ""),
                cc_addresses=payload.get("cc"),
                bcc_addresses=payload.get("bcc")
            )
            logger.info("send_command.completed")
        except Exception as e:
            logger.error("send_command.failed", error=str(e))
    
    async def _handle_send_html_command(self, payload: Dict[str, Any]):
        """Handle send HTML email command"""
        try:
            await self.client.send_html_email(
                to_addresses=payload.get("to", []),
                subject=payload.get("subject", ""),
                html_body=payload.get("html_body", ""),
                text_body=payload.get("text_body")
            )
            logger.info("send_html_command.completed")
        except Exception as e:
            logger.error("send_html_command.failed", error=str(e))


# Global consumer instance
event_consumer = EventConsumer()
