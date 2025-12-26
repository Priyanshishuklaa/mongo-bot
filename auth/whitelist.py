"""
Whitelist Authentication Module
===============================

Manages whitelisted phone numbers that are allowed to use the chatbot.

Features:
- Load whitelist from config/environment
- Check if number is authorized
- Admin functions to add/remove numbers
- Logging of unauthorized attempts

Usage:
    from auth.whitelist import WhitelistAuth, get_whitelist_auth
    
    auth = get_whitelist_auth()
    if auth.is_authorized("919876543210"):
        # Allow access
    else:
        # Deny access
"""

import os
import json
from typing import List, Optional, Set
from datetime import datetime

from utils.logger import get_logger

logger = get_logger(__name__)


class WhitelistAuth:
    """
    Manages phone number whitelist for chatbot access control.
    """
    
    def __init__(self, whitelist: List[str] = None, enabled: bool = True):
        """
        Initialize whitelist authentication.
        
        Args:
            whitelist: List of allowed phone numbers
            enabled: Whether whitelist checking is enabled
        """
        self.enabled = enabled
        self._whitelist: Set[str] = set()
        self._unauthorized_attempts: List[dict] = []
        
        # Load whitelist
        if whitelist:
            self.add_numbers(whitelist)
        
        # Also load from environment variable
        self._load_from_env()
        
        logger.info(f"✅ Whitelist auth initialized: {len(self._whitelist)} numbers, enabled={self.enabled}")
    
    def _load_from_env(self):
        """Load whitelist from environment variable."""
        env_whitelist = os.getenv("WHATSAPP_WHITELIST", "")
        
        if env_whitelist:
            # Support comma-separated or JSON array format
            try:
                # Try JSON array first
                numbers = json.loads(env_whitelist)
            except json.JSONDecodeError:
                # Fall back to comma-separated
                numbers = [n.strip() for n in env_whitelist.split(",") if n.strip()]
            
            self.add_numbers(numbers)
            logger.info(f"📱 Loaded {len(numbers)} numbers from environment")
    
    def _normalize_number(self, phone_number: str) -> str:
        """
        Normalize phone number for comparison.
        Removes spaces, dashes, plus sign, and leading zeros.
        
        Args:
            phone_number: Raw phone number
        
        Returns:
            Normalized phone number
        """
        if not phone_number:
            return ""
        
        # Remove common formatting characters
        normalized = phone_number.strip()
        normalized = normalized.replace(" ", "")
        normalized = normalized.replace("-", "")
        normalized = normalized.replace("(", "")
        normalized = normalized.replace(")", "")
        
        # Remove leading + if present
        if normalized.startswith("+"):
            normalized = normalized[1:]
        
        # Remove leading 00 (international prefix)
        if normalized.startswith("00"):
            normalized = normalized[2:]
        
        return normalized
    
    def is_authorized(self, phone_number: str) -> bool:
        """
        Check if a phone number is authorized to use the chatbot.
        
        Args:
            phone_number: Phone number to check
        
        Returns:
            True if authorized, False otherwise
        """
        # If whitelist is disabled, allow all
        if not self.enabled:
            return True
        
        # If whitelist is empty, allow all (no restrictions)
        if not self._whitelist:
            logger.warning("⚠️ Whitelist is empty - allowing all numbers")
            return True
        
        normalized = self._normalize_number(phone_number)
        is_allowed = normalized in self._whitelist
        
        if is_allowed:
            logger.info(f"✅ Authorized: {phone_number}")
        else:
            logger.warning(f"🚫 Unauthorized attempt: {phone_number}")
            self._log_unauthorized_attempt(phone_number)
        
        return is_allowed
    
    def _log_unauthorized_attempt(self, phone_number: str):
        """Log unauthorized access attempt."""
        self._unauthorized_attempts.append({
            "phone_number": phone_number,
            "timestamp": datetime.now().isoformat(),
        })
        
        # Keep only last 100 attempts
        if len(self._unauthorized_attempts) > 100:
            self._unauthorized_attempts = self._unauthorized_attempts[-100:]
    
    def add_number(self, phone_number: str) -> bool:
        """
        Add a phone number to the whitelist.
        
        Args:
            phone_number: Phone number to add
        
        Returns:
            True if added, False if already exists
        """
        normalized = self._normalize_number(phone_number)
        if normalized and normalized not in self._whitelist:
            self._whitelist.add(normalized)
            logger.info(f"➕ Added to whitelist: {phone_number}")
            return True
        return False
    
    def add_numbers(self, phone_numbers: List[str]) -> int:
        """
        Add multiple phone numbers to the whitelist.
        
        Args:
            phone_numbers: List of phone numbers to add
        
        Returns:
            Number of new numbers added
        """
        added = 0
        for number in phone_numbers:
            if self.add_number(number):
                added += 1
        return added
    
    def remove_number(self, phone_number: str) -> bool:
        """
        Remove a phone number from the whitelist.
        
        Args:
            phone_number: Phone number to remove
        
        Returns:
            True if removed, False if not found
        """
        normalized = self._normalize_number(phone_number)
        if normalized in self._whitelist:
            self._whitelist.remove(normalized)
            logger.info(f"➖ Removed from whitelist: {phone_number}")
            return True
        return False
    
    def get_whitelist(self) -> List[str]:
        """Get list of all whitelisted numbers."""
        return list(self._whitelist)
    
    def get_whitelist_count(self) -> int:
        """Get count of whitelisted numbers."""
        return len(self._whitelist)
    
    def get_unauthorized_attempts(self) -> List[dict]:
        """Get list of recent unauthorized attempts."""
        return self._unauthorized_attempts.copy()
    
    def clear_whitelist(self):
        """Clear all whitelisted numbers."""
        self._whitelist.clear()
        logger.info("🗑️ Whitelist cleared")
    
    def set_enabled(self, enabled: bool):
        """Enable or disable whitelist checking."""
        self.enabled = enabled
        logger.info(f"🔒 Whitelist {'enabled' if enabled else 'disabled'}")
    
    def get_status(self) -> dict:
        """Get whitelist status."""
        return {
            "enabled": self.enabled,
            "whitelisted_count": len(self._whitelist),
            "unauthorized_attempts": len(self._unauthorized_attempts),
            "whitelisted_numbers": list(self._whitelist)
        }


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_whitelist_auth: Optional[WhitelistAuth] = None


def get_whitelist_auth() -> WhitelistAuth:
    """Get the singleton whitelist auth instance."""
    global _whitelist_auth
    
    if _whitelist_auth is None:
        # Load configuration
        enabled = os.getenv("WHITELIST_ENABLED", "true").lower() == "true"
        
        # Load whitelist from environment or config
        whitelist_str = os.getenv("WHATSAPP_WHITELIST", "")
        
        whitelist = []
        if whitelist_str:
            try:
                whitelist = json.loads(whitelist_str)
            except json.JSONDecodeError:
                whitelist = [n.strip() for n in whitelist_str.split(",") if n.strip()]
        
        _whitelist_auth = WhitelistAuth(whitelist=whitelist, enabled=enabled)
    
    return _whitelist_auth


def reset_whitelist_auth():
    """Reset the singleton instance (for testing)."""
    global _whitelist_auth
    _whitelist_auth = None


# =============================================================================
# UNAUTHORIZED RESPONSE
# =============================================================================

def get_unauthorized_message() -> str:
    """Get message to send to unauthorized users."""
    return """🚫 *Access Denied*

Sorry, you are not authorized to use this service.

Please contact the administrator to request access.

Your phone number has been logged."""