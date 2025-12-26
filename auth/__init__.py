"""
Auth Package
============

Authentication and authorization for the WhatsApp MongoDB Chatbot.

Modules:
    - whitelist: Phone number whitelist management

Usage:
    from auth import get_whitelist_auth, get_unauthorized_message
    
    auth = get_whitelist_auth()
    if auth.is_authorized(phone_number):
        # Process message
    else:
        send_message(get_unauthorized_message())
"""

from auth.whitelist import (
    WhitelistAuth,
    get_whitelist_auth,
    reset_whitelist_auth,
    get_unauthorized_message
)

__all__ = [
    'WhitelistAuth',
    'get_whitelist_auth',
    'reset_whitelist_auth',
    'get_unauthorized_message'
]