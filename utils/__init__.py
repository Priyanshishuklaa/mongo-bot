"""
Utils Package
=============

Utility modules for the WhatsApp MongoDB Chatbot.

Modules:
    - logger: Centralized logging configuration
    - message_formatter: Message formatting for WhatsApp
    - date_utils: Date extraction and calculation

Usage:
    from utils.logger import get_logger
    from utils.message_formatter import format_for_whatsapp
    from utils.date_utils import extract_dates_from_query
"""

from utils.logger import get_logger, setup_logging
from utils.message_formatter import (
    format_for_whatsapp,
    format_error_message,
    format_success_message,
    format_schema_message,
    format_help_message
)
from utils.date_utils import (
    DateExtractor,
    get_date_extractor,
    extract_dates_from_query,
    get_date_context_for_prompt
)

__all__ = [
    # Logger
    'get_logger',
    'setup_logging',
    # Message formatter
    'format_for_whatsapp',
    'format_error_message',
    'format_success_message',
    'format_schema_message',
    'format_help_message',
    # Date utils
    'DateExtractor',
    'get_date_extractor',
    'extract_dates_from_query',
    'get_date_context_for_prompt'
]