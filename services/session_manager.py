"""
Session Manager Module
======================

Manages user sessions for WhatsApp conversations.
Stores conversation history for context-aware responses.
"""

import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List
from collections import deque

from utils.logger import get_logger

logger = get_logger(__name__)


class SessionManager:
    """
    Manages user sessions for WhatsApp conversations.
    
    Features:
    - Thread ID management
    - Conversation history (last N messages)
    - Last query/response tracking for follow-ups
    """
    
    # Maximum messages to keep in history per user
    MAX_HISTORY = 10
    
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
                'last_activity': datetime.now(),
                'last_query': None,
                'last_response': None,
                'last_results': None,
                'history': deque(maxlen=self.MAX_HISTORY)
            }
            logger.info(f"📱 New session for {phone_number}")
        
        self._sessions[phone_number]['message_count'] += 1
        self._sessions[phone_number]['last_activity'] = datetime.now()
        
        return self._sessions[phone_number]['thread_id']
    
    def save_interaction(
        self, 
        phone_number: str, 
        query: str, 
        response: str,
        results: List[Dict] = None
    ):
        """Save the last query and response for follow-up questions."""
        if phone_number in self._sessions:
            session = self._sessions[phone_number]
            session['last_query'] = query
            session['last_response'] = response
            session['last_results'] = results
            session['last_interaction_time'] = datetime.now()
            
            # Add to history
            session['history'].append({
                'query': query,
                'response': response[:500] if response else None,  # Truncate for memory
                'timestamp': datetime.now().isoformat()
            })
            
            logger.debug(f"💾 Saved interaction for {phone_number}")
    
    def get_last_interaction(self, phone_number: str) -> Optional[Dict]:
        """Get the last query and response for a user."""
        if phone_number in self._sessions:
            session = self._sessions[phone_number]
            if session.get('last_query'):
                return {
                    'query': session['last_query'],
                    'response': session['last_response'],
                    'results': session.get('last_results'),
                    'time': session.get('last_interaction_time')
                }
        return None
    
    def get_conversation_history(self, phone_number: str, limit: int = 5) -> List[Dict]:
        """Get recent conversation history for a user."""
        if phone_number in self._sessions:
            history = list(self._sessions[phone_number].get('history', []))
            return history[-limit:] if limit else history
        return []
    
    def get_context_summary(self, phone_number: str) -> str:
        """Get a summary of recent context for the LLM."""
        last = self.get_last_interaction(phone_number)
        if not last:
            return ""
        
        return f"""
## PREVIOUS CONVERSATION CONTEXT
User's last question: "{last['query']}"
Bot's last response summary: {last['response'][:300] if last['response'] else 'None'}...
"""
    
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
                    'last_activity': data['last_activity'].isoformat(),
                    'last_query': data.get('last_query', '')[:50] if data.get('last_query') else None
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