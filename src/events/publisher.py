"""
Event Publisher for Email Connector
"""
import json
import uuid
from typing import Optional, Dict, Any
from datetime import datetime
from enum import Enum

import aio_pika
import structlog

from src.config import get_settings

logger = structlog.get_logger()
settings = get_settings()


class EventType(str, Enum):
    MESSAGE_RECEIVED = "message.received"
    MESSAGE_SENT = "message.sent"
    CONNECTION_STATUS = "connection.status"
    ERROR = "error"


class EventPublisher:
    """Publishes events to RabbitMQ"""
    
    def __init__(self):
        self._connection: Optional[aio_pika.RobustConnection] = None
        self._channel: Optional[aio_pika.Channel] = None
        self._exchange: Optional[aio_pika.Exchange] = None
    
    async def initialize(self) -> None:
        """Initialize connection to RabbitMQ"""
        try:
            self._connection = await aio_pika.connect_robust(
                settings.RABBITMQ_URL,
                retry=True,
                retry_delay=5
            )
            self._channel = await self._connection.channel()
            
            self._exchange = await self._channel.declare_exchange(
                "channel_connectors",
                aio_pika.ExchangeType.TOPIC,
                durable=True
            )
            
            logger.info("event_publisher.initialized")
        except Exception as e:
            logger.error("event_publisher.init_failed", error=str(e))
    
    async def close(self) -> None:
        """Close connection"""
        if self._connection:
            await self._connection.close()
            logger.info("event_publisher.closed")
    
    async def publish(
        self,
        event_type: str,
        payload: Dict[str, Any]
    ) -> bool:
        """Publish an event"""
        if not self._exchange:
            return False
        
        event = {
            "id": str(uuid.uuid4()),
            "type": event_type,
            "timestamp": datetime.utcnow().isoformat(),
            "service": settings.SERVICE_NAME,
            "payload": payload
        }
        
        try:
            message = aio_pika.Message(
                body=json.dumps(event, default=str).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            
            routing_key = f"email.{event_type}"
            await self._exchange.publish(message, routing_key=routing_key)
            return True
            
        except Exception as e:
            logger.error("event_publish_failed", error=str(e))
            return False
    
    async def publish_message_received(
        self,
        message_id: str,
        channel_type: str,
        sender_id: str,
        sender_name: Optional[str] = None,
        message_type: str = "email",
        content: Optional[str] = None,
        raw_payload: Optional[Dict] = None
    ) -> bool:
        """Publish message received event"""
        return await self.publish(
            EventType.MESSAGE_RECEIVED.value,
            {
                "message_id": message_id,
                "channel_type": channel_type,
                "sender_id": sender_id,
                "sender_name": sender_name,
                "message_type": message_type,
                "content_preview": content[:200] if content else None,
                "raw_payload": raw_payload
            }
        )
    
    async def publish_message_sent(
        self,
        message_id: str,
        channel_type: str,
        recipient_id: str,
        message_type: str = "email"
    ) -> bool:
        """Publish message sent event"""
        return await self.publish(
            EventType.MESSAGE_SENT.value,
            {
                "message_id": message_id,
                "channel_type": channel_type,
                "recipient_id": recipient_id,
                "message_type": message_type
            }
        )
    
    async def publish_connection_status(
        self,
        status: str,
        details: Optional[Dict] = None
    ) -> bool:
        """Publish connection status event"""
        return await self.publish(
            EventType.CONNECTION_STATUS.value,
            {
                "status": status,
                "channel": "email",
                "details": details or {}
            }
        )


# Global publisher instance
event_publisher = EventPublisher()
