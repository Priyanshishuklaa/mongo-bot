"""
Chatbot Service Module
======================

Provides a service wrapper around the MongoDB ReAct chatbot.
"""

from typing import Optional, Any, Dict

from utils.logger import get_logger

logger = get_logger(__name__)


class ChatbotError(Exception):
    """Custom exception for chatbot-related errors."""
    pass


_chatbot_instance = None


def get_chatbot():
    """Get or initialize the MongoDB chatbot instance."""
    global _chatbot_instance
    
    if _chatbot_instance is None:
        _chatbot_instance = _initialize_chatbot()
    
    return _chatbot_instance


def _initialize_chatbot():
    """Initialize a new chatbot instance."""
    try:
        logger.info("🤖 Initializing MongoDB ReAct Chatbot...")
        
        from core.react_agent import ReActMongoAgent
        chatbot = ReActMongoAgent()
        
        logger.info("✅ Chatbot initialized successfully")
        return chatbot
        
    except ImportError as e:
        logger.error(f"❌ Import error: {e}")
        raise ChatbotError(f"Chatbot module not found: {e}")
    except Exception as e:
        logger.error(f"❌ Initialization failed: {e}")
        raise ChatbotError(f"Chatbot initialization failed: {e}")


def reset_chatbot() -> None:
    """Reset the chatbot instance."""
    global _chatbot_instance
    _chatbot_instance = None
    logger.info("🔄 Chatbot reset")


def is_chatbot_initialized() -> bool:
    """Check if chatbot has been initialized."""
    return _chatbot_instance is not None


def get_chatbot_status() -> Dict[str, Any]:
    """Get chatbot status."""
    if _chatbot_instance is None:
        return {'initialized': False, 'status': 'not_started'}
    
    try:
        return {
            'initialized': True,
            'status': 'running',
            'collections': len(_chatbot_instance.schema.collection_list)
        }
    except Exception as e:
        return {'initialized': True, 'status': 'error', 'error': str(e)}