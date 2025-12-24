"""
Session Manager Module
======================

Manages user sessions for WhatsApp conversations.
"""

import uuid
from datetime import datetime
from typing import Dict, Any, Optional

from utils.logger import get_logger

logger = get_logger(__name__)


class SessionManager:
    """Manages user sessions for WhatsApp conversations."""
    
    def __init__(self):
        self._sessions: Dict[str, Dict[str, Any]] = {}
    
    def get_or_create_session(self, phone_number: str) -> str:
        """Get existing session or create new one for a phone number."""
        if phone_number not in self._sessions:
            thread_id = f"whatsapp_{phone_number}_{uuid.uuid4().hex[:8]}"
            self._sessions[phone_number] = {
                'thread_id': thread_id,
                'created_at': datetime.now(),
                'message_count': 0,
                'last_activity': datetime.now()
            }
            logger.info(f"📱 New session for {phone_number}")
        
        self._sessions[phone_number]['message_count'] += 1
        self._sessions[phone_number]['last_activity'] = datetime.now()
        
        return self._sessions[phone_number]['thread_id']
    
    def clear_session(self, phone_number: str) -> bool:
        """Clear a specific user's session."""
        if phone_number in self._sessions:
            del self._sessions[phone_number]
            logger.info(f"🗑️ Session cleared for {phone_number}")
            return True
        return False
    
    def get_active_session_count(self) -> int:
        """Get number of active sessions."""
        return len(self._sessions)
    
    def get_all_sessions_summary(self) -> Dict[str, Any]:
        """Get summary of all active sessions."""
        return {
            'active_sessions': len(self._sessions),
            'total_messages': sum(s['message_count'] for s in self._sessions.values()),
            'sessions': [
                {
                    'phone': phone,
                    'thread_id': data['thread_id'],
                    'message_count': data['message_count'],
                    'last_activity': data['last_activity'].isoformat()
                }
                for phone, data in self._sessions.items()
            ]
        }


_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """Get the singleton session manager instance."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager