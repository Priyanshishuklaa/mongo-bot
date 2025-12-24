"""
Chatbot Service Module
======================

This module provides a service wrapper around the MongoDB ReAct chatbot.

Features:
- Lazy initialization (chatbot created on first use)
- Singleton pattern (single instance reused)
- Error handling and logging
- Easy access to chatbot functionality

The chatbot is initialized on first use to avoid startup delays
and allow for configuration changes.

Usage:
    from services.chatbot_service import get_chatbot
    
    bot = get_chatbot()
    response = bot.chat("Show all customers")
"""

from typing import Optional, Any, Dict

from utils.logger import get_logger

# Module logger
logger = get_logger(__name__)


# =============================================================================
# CUSTOM EXCEPTION
# =============================================================================

class ChatbotError(Exception):
    """
    Custom exception for chatbot-related errors.
    
    Raised when chatbot initialization or operation fails.
    """
    pass


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_chatbot_instance = None


# =============================================================================
# MAIN FUNCTIONS
# =============================================================================

def get_chatbot():
    """
    Get or initialize the MongoDB chatbot instance.
    
    Uses lazy initialization - chatbot is only created on first call.
    Subsequent calls return the same instance (singleton pattern).
    
    Returns:
        MongoDBChatbot: The chatbot instance
    
    Raises:
        ChatbotError: If chatbot initialization fails
    
    Example:
        >>> bot = get_chatbot()
        >>> response = bot.chat("Show all customers")
        >>> print(response)
    """
    global _chatbot_instance
    
    if _chatbot_instance is None:
        _chatbot_instance = _initialize_chatbot()
    
    return _chatbot_instance


def _initialize_chatbot():
    """
    Initialize a new chatbot instance.
    
    Called internally by get_chatbot() on first use.
    
    Returns:
        MongoDBChatbot: New chatbot instance
    
    Raises:
        ChatbotError: If initialization fails
    """
    try:
        logger.info("🤖 Initializing MongoDB ReAct Chatbot...")
        
        # Import the chatbot class
        # NOTE: chat_engine.py should contain your chat_4.py code
        from chat_engine import MongoDBChatbot
        
        chatbot = MongoDBChatbot()
        
        logger.info("✅ MongoDB Chatbot initialized successfully")
        
        return chatbot
        
    except ImportError as e:
        logger.error(f"❌ Failed to import chatbot module: {e}")
        raise ChatbotError(
            f"Chatbot module not found: {e}. "
            "Make sure chat_engine.py exists with MongoDBChatbot class."
        )
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize chatbot: {e}")
        raise ChatbotError(f"Chatbot initialization failed: {e}")


def reset_chatbot() -> None:
    """
    Reset the chatbot instance.
    
    Forces re-initialization on next get_chatbot() call.
    Useful for testing or after configuration changes.
    
    Example:
        >>> reset_chatbot()
        >>> bot = get_chatbot()  # Creates fresh instance
    """
    global _chatbot_instance
    _chatbot_instance = None
    logger.info("🔄 Chatbot instance reset")


def is_chatbot_initialized() -> bool:
    """
    Check if chatbot has been initialized.
    
    Returns:
        bool: True if chatbot is initialized
    """
    return _chatbot_instance is not None


def get_chatbot_status() -> Dict[str, Any]:
    """
    Get chatbot status without initializing it.
    
    Returns:
        Dict with status information
    
    Example:
        >>> status = get_chatbot_status()
        >>> if status['initialized']:
        ...     print(f"Database: {status['database']}")
    """
    if _chatbot_instance is None:
        return {
            'initialized': False,
            'status': 'not_started'
        }
    
    try:
        return {
            'initialized': True,
            'status': 'running',
            'database': _chatbot_instance.config.mongodb.database_name,
            'collections': len(_chatbot_instance.schema_manager.collection_list),
            'max_attempts': _chatbot_instance.config.agent.max_attempts
        }
    except Exception as e:
        return {
            'initialized': True,
            'status': 'error',
            'error': str(e)
        }