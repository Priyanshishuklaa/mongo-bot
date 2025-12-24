"""
Logger Module
=============

Centralized logging configuration for the application.

Usage:
    from utils.logger import get_logger, setup_logging
    
    logger = get_logger(__name__)
    logger.info("Something happened")
"""

import logging
from typing import Optional

DEFAULT_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
DEFAULT_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

_is_configured: bool = False


def setup_logging(
    level: int = logging.INFO,
    log_format: str = DEFAULT_FORMAT,
    date_format: str = DEFAULT_DATE_FORMAT
) -> None:
    """Configure logging for the entire application."""
    global _is_configured
    
    logging.basicConfig(
        level=level,
        format=log_format,
        datefmt=date_format
    )
    
    _is_configured = True


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance for a module."""
    global _is_configured
    
    if not _is_configured:
        setup_logging()
    
    return logging.getLogger(name)


def set_level(level: int, logger_name: Optional[str] = None) -> None:
    """Change logging level dynamically."""
    if logger_name:
        logging.getLogger(logger_name).setLevel(level)
    else:
        logging.getLogger().setLevel(level)