"""
Session Manager Module
======================

This module manages user sessions for WhatsApp conversations.

Features:
- Create and track unique sessions per phone number
- Track message counts per session
- Support session clearing and statistics

Each user gets a unique thread_id that persists across messages,
allowing the chatbot to maintain conversation context.

Usage:
    from services.session_manager import get_session_manager
    
    sessions = get_session_manager()
    thread_id = sessions.get_or_create_session("919876543210")
"""

import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List

from utils.logger import get_logger

# Module logger
logger = get_logger(__name__)


# =============================================================================
# SESSION MANAGER CLASS
# =============================================================================

class SessionManager:
    """
    Manages user sessions for WhatsApp conversations.
    
    Each user (identified by phone number) gets a unique session containing:
    - thread_id: Unique identifier for conversation context
    - message_count: Number of messages in session
    - created_at: When session was created
    - last_activity: Last message timestamp
    
    Attributes:
        _sessions: Internal storage for session data
    
    Example:
        >>> manager = SessionManager()
        >>> thread_id = manager.get_or_create_session("919876543210")
        >>> print(thread_id)
        'whatsapp_919876543210_a1b2c3d4'
    """
    
    def __init__(self):
        """Initialize session manager with empty session storage."""
        self._sessions: Dict[str, Dict[str, Any]] = {}
    
    # =========================================================================
    # SESSION CREATION & RETRIEVAL
    # =========================================================================
    
    def get_or_create_session(self, phone_number: str) -> str:
        """
        Get existing session or create new one for a phone number.
        
        If user has an active session, returns their existing thread_id.
        Otherwise creates a new session. Also increments message count.
        
        Args:
            phone_number: User's phone number with country code
        
        Returns:
            str: The thread_id for this user's session
        
        Example:
            >>> thread_id = manager.get_or_create_session("919876543210")
            >>> # First call creates session
            >>> thread_id2 = manager.get_or_create_session("919876543210")
            >>> # Returns same session
            >>> assert thread_id == thread_id2
        """
        if phone_number not in self._sessions:
            # Create new session with unique thread_id
            thread_id = f"whatsapp_{phone_number}_{uuid.uuid4().hex[:8]}"
            self._sessions[phone_number] = {
                'thread_id': thread_id,
                'created_at': datetime.now(),
                'message_count': 0,
                'last_activity': datetime.now()
            }
            logger.info(f"📱 New session created for {phone_number}")
        
        # Update activity and increment message count
        self._sessions[phone_number]['message_count'] += 1
        self._sessions[phone_number]['last_activity'] = datetime.now()
        
        return self._sessions[phone_number]['thread_id']
    
    def get_session(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """
        Get session data without creating new session.
        
        Args:
            phone_number: User's phone number
        
        Returns:
            Session data dict or None if no session exists
        """
        return self._sessions.get(phone_number)
    
    def session_exists(self, phone_number: str) -> bool:
        """
        Check if a session exists for a phone number.
        
        Args:
            phone_number: User's phone number
        
        Returns:
            bool: True if session exists
        """
        return phone_number in self._sessions
    
    # =========================================================================
    # SESSION CLEARING
    # =========================================================================
    
    def clear_session(self, phone_number: str) -> bool:
        """
        Clear/delete a specific user's session.
        
        Args:
            phone_number: User's phone number
        
        Returns:
            bool: True if session was cleared, False if no session existed
        """
        if phone_number in self._sessions:
            del self._sessions[phone_number]
            logger.info(f"🗑️ Session cleared for {phone_number}")
            return True
        return False
    
    def clear_all_sessions(self) -> int:
        """
        Clear all active sessions.
        
        Returns:
            int: Number of sessions cleared
        """
        count = len(self._sessions)
        self._sessions.clear()
        logger.info(f"🗑️ Cleared all {count} sessions")
        return count
    
    # =========================================================================
    # STATISTICS
    # =========================================================================
    
    def get_active_session_count(self) -> int:
        """
        Get number of active sessions.
        
        Returns:
            int: Count of active sessions
        """
        return len(self._sessions)
    
    def get_total_message_count(self) -> int:
        """
        Get total messages across all sessions.
        
        Returns:
            int: Total message count
        """
        return sum(s['message_count'] for s in self._sessions.values())
    
    def get_all_sessions_summary(self) -> Dict[str, Any]:
        """
        Get summary of all active sessions.
        
        Returns:
            Dict with active_sessions count, total_messages, and session list
        """
        return {
            'active_sessions': self.get_active_session_count(),
            'total_messages': self.get_total_message_count(),
            'sessions': [
                {
                    'phone': phone,
                    'thread_id': data['thread_id'],
                    'message_count': data['message_count'],
                    'created_at': data['created_at'].isoformat(),
                    'last_activity': data['last_activity'].isoformat()
                }
                for phone, data in self._sessions.items()
            ]
        }


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """
    Get the singleton session manager instance.
    
    Returns:
        SessionManager: Shared session manager instance
    
    Example:
        >>> sessions = get_session_manager()
        >>> thread_id = sessions.get_or_create_session("123456789")
    """
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager