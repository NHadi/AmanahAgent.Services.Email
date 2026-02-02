"""
Email Attachment Handling
"""
import base64
import hashlib
import mimetypes
from typing import Dict, Any, Optional
from pathlib import Path


class AttachmentHandler:
    """Handle email attachments"""
    
    MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024  # 25MB
    
    ALLOWED_MIME_TYPES = {
        "image/jpeg", "image/png", "image/gif", "image/webp",
        "application/pdf",
        "text/plain", "text/csv",
        "application/vnd.openxmlformats-officedocument",
        "application/msword",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    }
    
    BLOCKED_EXTENSIONS = {
        ".exe", ".dll", ".bat", ".cmd", ".sh",
        ".php", ".jsp", ".asp", ".aspx",
        ".zip", ".rar", ".7z"
    }
    
    @classmethod
    def validate_attachment(
        cls,
        filename: str,
        content_type: str,
        size: int,
        data: Optional[bytes] = None
    ) -> Dict[str, Any]:
        """Validate attachment"""
        result = {
            "valid": True,
            "filename": filename,
            "content_type": content_type,
            "size": size,
            "warnings": [],
            "errors": []
        }
        
        # Check size
        if size > cls.MAX_ATTACHMENT_SIZE:
            result["valid"] = False
            result["errors"].append(f"Attachment exceeds max size of {cls.MAX_ATTACHMENT_SIZE / 1024 / 1024}MB")
        
        # Check extension
        ext = Path(filename).suffix.lower()
        if ext in cls.BLOCKED_EXTENSIONS:
            result["valid"] = False
            result["errors"].append(f"File type '{ext}' is blocked for security reasons")
        
        # Check MIME type
        if not any(content_type.startswith(allowed) for allowed in cls.ALLOWED_MIME_TYPES):
            result["warnings"].append(f"MIME type '{content_type}' may not be supported")
        
        # Calculate hash if data provided
        if data:
            result["hash"] = hashlib.sha256(data).hexdigest()
        
        return result
    
    @classmethod
    def process_attachment(cls, attachment_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process and sanitize attachment"""
        filename = attachment_data.get("filename", "unnamed")
        content_type = attachment_data.get("content_type", "application/octet-stream")
        data = attachment_data.get("data")
        
        # If data is base64 string, decode it
        if isinstance(data, str):
            try:
                data = base64.b64decode(data)
            except Exception:
                data = None
        
        size = len(data) if data else 0
        
        # Validate
        validation = cls.validate_attachment(filename, content_type, size, data)
        
        # Sanitize filename
        safe_filename = cls._sanitize_filename(filename)
        validation["safe_filename"] = safe_filename
        
        return validation
    
    @classmethod
    def _sanitize_filename(cls, filename: str) -> str:
        """Sanitize filename for safe storage"""
        import re
        # Remove path components and unsafe characters
        filename = Path(filename).name
        filename = re.sub(r'[^\w\s.-]', '_', filename)
        # Limit length
        if len(filename) > 255:
            name, ext = Path(filename).stem, Path(filename).suffix
            filename = name[:250] + ext
        return filename
    
    @classmethod
    def get_content_type(cls, filename: str) -> str:
        """Guess content type from filename"""
        content_type, _ = mimetypes.guess_type(filename)
        return content_type or "application/octet-stream"
    
    @classmethod
    def create_inline_image(
        cls,
        cid: str,
        filename: str,
        data: bytes
    ) -> Dict[str, Any]:
        """Create inline image attachment"""
        content_type = cls.get_content_type(filename)
        
        return {
            "content_type": content_type,
            "filename": filename,
            "content_id": cid,
            "data": base64.b64encode(data).decode(),
            "disposition": "inline"
        }
