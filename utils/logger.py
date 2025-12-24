"""
Logger Module
=============

This module provides centralized logging configuration for the application.

Features:
- Consistent log format across all modules
- Configurable log levels
- Easy logger retrieval for any module

Usage:
    from utils.logger import get_logger, setup_logging
    
    # Setup at app startup (optional - auto-setup on first get_logger)
    setup_logging(level=logging.INFO)
    
    # Get logger in any module
    logger = get_logger(__name__)
    logger.info("Something happened")
    logger.error("Something went wrong", exc_info=True)
"""

import logging
from typing import Optional

# =============================================================================
# CONFIGURATION
# =============================================================================

# Default log format: timestamp - module - level - message
DEFAULT_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
DEFAULT_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# Track if logging has been configured
_is_configured: bool = False


# =============================================================================
# MAIN FUNCTIONS
# =============================================================================

def setup_logging(
    level: int = logging.INFO,
    log_format: str = DEFAULT_FORMAT,
    date_format: str = DEFAULT_DATE_FORMAT
) -> None:
    """
    Configure logging for the entire application.
    
    Call this once at application startup. If not called, logging will
    be auto-configured on first get_logger() call.
    
    Args:
        level: Logging level (logging.DEBUG, logging.INFO, etc.)
        log_format: Format string for log messages
        date_format: Format string for timestamps
    
    Example:
        >>> import logging
        >>> setup_logging(level=logging.DEBUG)
    """
    global _is_configured
    
    logging.basicConfig(
        level=level,
        format=log_format,
        datefmt=date_format
    )
    
    _is_configured = True


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a module.
    
    This is the main function to use throughout the application.
    Pass __name__ to get a logger named after the current module.
    
    Args:
        name: Logger name (typically __name__ of the calling module)
    
    Returns:
        logging.Logger: Configured logger instance
    
    Example:
        >>> logger = get_logger(__name__)
        >>> logger.info("Application started")
        >>> logger.warning("Something might be wrong")
        >>> logger.error("Something failed", exc_info=True)
    """
    global _is_configured
    
    # Auto-configure if not done yet
    if not _is_configured:
        setup_logging()
    
    return logging.getLogger(name)


def set_level(level: int, logger_name: Optional[str] = None) -> None:
    """
    Change logging level dynamically.
    
    Args:
        level: New logging level
        logger_name: Specific logger name, or None for root logger
    
    Example:
        >>> set_level(logging.DEBUG)  # Set root logger to DEBUG
        >>> set_level(logging.WARNING, 'services.whatsapp')  # Specific logger
    """
    if logger_name:
        logging.getLogger(logger_name).setLevel(level)
    else:
        logging.getLogger().setLevel(level)