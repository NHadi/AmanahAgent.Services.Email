"""
IMAP Client for receiving emails
"""
import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import aioimaplib
from email import message_from_bytes
from email.utils import parsedate_to_datetime

from src.config import get_settings
from src.parser import EmailParser

settings = get_settings()


class IMAPError(Exception):
    """IMAP error"""
    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)


class IMAPClient:
    """Async IMAP client"""
    
    def __init__(self):
        self.host = settings.IMAP_HOST
        self.port = settings.IMAP_PORT
        self.username = settings.IMAP_USERNAME
        self.password = settings.IMAP_PASSWORD
        self.use_ssl = settings.IMAP_USE_SSL
        self._client: Optional[aioimaplib.IMAP4_SSL] = None
        self._parser = EmailParser()
    
    async def _get_client(self) -> aioimaplib.IMAP4_SSL:
        """Get or create IMAP client"""
        if self._client is None:
            if self.use_ssl:
                self._client = aioimaplib.IMAP4_SSL(host=self.host, port=self.port)
            else:
                self._client = aioimaplib.IMAP4(host=self.host, port=self.port)
            
            await self._client.wait_hello_from_server()
            
            if self.username and self.password:
                await self._client.login(self.username, self.password)
        
        return self._client
    
    async def check_connection(self) -> bool:
        """Check IMAP connection"""
        try:
            client = await self._get_client()
            await client.noop()
            return True
        except Exception:
            return False
    
    async def list_folders(self) -> List[tuple]:
        """List all folders/mailboxes"""
        client = await self._get_client()
        
        response = await client.list()
        if response.result != "OK":
            raise IMAPError("Failed to list folders")
        
        folders = []
        for line in response.lines:
            if line:
                # Parse: (\\Flags) "/" "Folder Name"
                decoded = line.decode() if isinstance(line, bytes) else line
                folders.append(aioimaplib.imap4.parse_list_response(decoded))
        
        return folders
    
    async def fetch_messages(
        self,
        folder: str = "INBOX",
        limit: int = 50,
        since: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch message headers from folder"""
        client = await self._get_client()
        
        # Select folder
        response = await client.select(folder)
        if response.result != "OK":
            raise IMAPError(f"Failed to select folder: {folder}")
        
        # Build search criteria
        search_criteria = "ALL"
        if since:
            date = datetime.fromisoformat(since)
            search_criteria = f'(SINCE "{date.strftime("%d-%b-%Y")}")'
        
        # Search for messages
        response = await client.search(search_criteria)
        if response.result != "OK":
            raise IMAPError("Failed to search messages")
        
        message_ids = response.lines[0].decode().split()
        message_ids = message_ids[-limit:]  # Get last N messages
        
        messages = []
        for msg_id in reversed(message_ids):  # Most recent first
            try:
                msg_data = await self._fetch_message_data(client, msg_id)
                if msg_data:
                    messages.append(msg_data)
            except Exception as e:
                # Log error but continue with other messages
                print(f"Error fetching message {msg_id}: {e}")
        
        return messages
    
    async def fetch_message(
        self,
        folder: str,
        message_id: str,
        include_body: bool = True
    ) -> Optional[Dict[str, Any]]:
        """Fetch a specific message by ID"""
        client = await self._get_client()
        
        # Select folder
        response = await client.select(folder)
        if response.result != "OK":
            raise IMAPError(f"Failed to select folder: {folder}")
        
        return await self._fetch_message_data(
            client,
            message_id,
            include_body=include_body
        )
    
    async def _fetch_message_data(
        self,
        client: aioimaplib.IMAP4_SSL,
        msg_id: str,
        include_body: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Fetch and parse a single message"""
        # Fetch headers
        response = await client.fetch(
            msg_id,
            "(BODY.PEEK[HEADER])"
        )
        
        if response.result != "OK":
            return None
        
        # Parse header
        header_data = response.lines[1]
        msg = message_from_bytes(header_data)
        
        result = {
            "id": msg_id,
            "subject": msg.get("Subject", ""),
            "from": msg.get("From", ""),
            "to": msg.get("To", ""),
            "cc": msg.get("Cc", ""),
            "date": msg.get("Date", ""),
            "message_id": msg.get("Message-ID", ""),
        }
        
        # Parse date
        try:
            parsed_date = parsedate_to_datetime(result["date"])
            result["parsed_date"] = parsed_date.isoformat()
        except Exception:
            result["parsed_date"] = None
        
        # Fetch body if requested
        if include_body:
            try:
                body_response = await client.fetch(
                    msg_id,
                    "(BODY.PEEK[TEXT])"
                )
                if body_response.result == "OK":
                    body_data = body_response.lines[1]
                    parsed = self._parser.parse_bytes(header_data + b"\r\n\r\n" + body_data)
                    result["body"] = parsed.get("body", "")
                    result["html"] = parsed.get("html", "")
                    result["attachments"] = parsed.get("attachments", [])
            except Exception as e:
                result["body_error"] = str(e)
        
        return result
    
    async def mark_as_read(self, folder: str, message_id: str) -> bool:
        """Mark message as read"""
        client = await self._get_client()
        
        await client.select(folder)
        response = await client.store(message_id, "+FLAGS", "(\\Seen)")
        
        return response.result == "OK"
    
    async def move_message(
        self,
        folder: str,
        message_id: str,
        target_folder: str
    ) -> bool:
        """Move message to another folder"""
        client = await self._get_client()
        
        await client.select(folder)
        
        # Copy to target
        response = await client.copy(message_id, target_folder)
        if response.result != "OK":
            return False
        
        # Delete from source
        await client.store(message_id, "+FLAGS", "(\\Deleted)")
        await client.expunge()
        
        return True
    
    async def close(self):
        """Close IMAP connection"""
        if self._client:
            await self._client.logout()
            self._client = None
