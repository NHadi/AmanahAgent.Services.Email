"""
Email Parser
"""
from typing import Dict, Any, List
from email import message_from_bytes
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from email.header import decode_header
import base64


class EmailParser:
    """Parse email messages"""
    
    def parse_bytes(self, data: bytes) -> Dict[str, Any]:
        """Parse email from bytes"""
        msg = message_from_bytes(data)
        return self.parse_message(msg)
    
    def parse_message(self, msg: Message) -> Dict[str, Any]:
        """Parse email message"""
        result = {
            "headers": dict(msg.items()),
            "subject": self._decode_header(msg.get("Subject", "")),
            "from": self._parse_address(msg.get("From", "")),
            "to": self._parse_addresses(msg.get("To", "")),
            "cc": self._parse_addresses(msg.get("Cc", "")),
            "date": msg.get("Date", ""),
            "message_id": msg.get("Message-ID", ""),
            "body": "",
            "html": "",
            "attachments": []
        }
        
        # Parse date
        try:
            result["parsed_date"] = parsedate_to_datetime(result["date"]).isoformat()
        except Exception:
            result["parsed_date"] = None
        
        # Walk through parts
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = part.get("Content-Disposition", "")
            
            if "attachment" in content_disposition:
                # This is an attachment
                attachment = self._parse_attachment(part)
                if attachment:
                    result["attachments"].append(attachment)
            elif content_type == "text/plain":
                # Plain text body
                charset = part.get_content_charset() or "utf-8"
                try:
                    result["body"] = part.get_payload(decode=True).decode(charset)
                except Exception:
                    result["body"] = part.get_payload()
            elif content_type == "text/html":
                # HTML body
                charset = part.get_content_charset() or "utf-8"
                try:
                    result["html"] = part.get_payload(decode=True).decode(charset)
                except Exception:
                    result["html"] = part.get_payload()
        
        return result
    
    def _decode_header(self, value: str) -> str:
        """Decode email header"""
        if not value:
            return ""
        
        decoded_parts = decode_header(value)
        result = []
        
        for part, charset in decoded_parts:
            if isinstance(part, bytes):
                try:
                    result.append(part.decode(charset or "utf-8"))
                except Exception:
                    result.append(part.decode("utf-8", errors="replace"))
            else:
                result.append(part)
        
        return "".join(result)
    
    def _parse_address(self, address: str) -> Dict[str, str]:
        """Parse single email address"""
        name, email = parseaddr(address)
        return {
            "name": self._decode_header(name),
            "email": email
        }
    
    def _parse_addresses(self, addresses: str) -> List[Dict[str, str]]:
        """Parse multiple email addresses"""
        if not addresses:
            return []
        
        result = []
        for addr in addresses.split(","):
            parsed = self._parse_address(addr.strip())
            if parsed["email"]:
                result.append(parsed)
        
        return result
    
    def _parse_attachment(self, part: Message) -> Dict[str, Any]:
        """Parse attachment part"""
        filename = part.get_filename()
        if filename:
            filename = self._decode_header(filename)
        
        content_type = part.get_content_type()
        payload = part.get_payload(decode=True)
        
        return {
            "filename": filename or "unnamed",
            "content_type": content_type,
            "size": len(payload) if payload else 0,
            "data": base64.b64encode(payload).decode() if payload else None
        }
    
    def extract_text_from_html(self, html: str) -> str:
        """Extract plain text from HTML"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            return soup.get_text(separator=" ", strip=True)
        except ImportError:
            # Fallback: simple regex-based extraction
            import re
            text = re.sub(r"<[^>]+>", " ", html)
            return " ".join(text.split())
