"""
WhatsApp Service Module
=======================

This module handles all WhatsApp Business API interactions.

Features:
- Send text messages via WhatsApp Cloud API
- Verify webhook subscriptions
- Parse incoming webhook payloads

Dependencies:
    - requests: For HTTP calls to Meta Graph API
    - config: For WhatsApp configuration

Usage:
    from services.whatsapp_service import get_whatsapp_service
    
    wa = get_whatsapp_service()
    wa.send_message("919876543210", "Hello!")
"""

import requests
from typing import Dict, Any, List, Optional

from config import config
from utils.logger import get_logger

# Module logger
logger = get_logger(__name__)


# =============================================================================
# CUSTOM EXCEPTION
# =============================================================================

class WhatsAppError(Exception):
    """
    Custom exception for WhatsApp API errors.
    
    Raised when WhatsApp API calls fail.
    """
    pass


# =============================================================================
# WHATSAPP SERVICE CLASS
# =============================================================================

class WhatsAppService:
    """
    Service class for WhatsApp Business API interactions.
    
    This class provides methods to:
    - Send text messages to WhatsApp users
    - Verify webhook subscriptions from Meta
    - Parse incoming webhook message payloads
    
    Attributes:
        token: WhatsApp API access token
        phone_number_id: WhatsApp Business phone number ID
        verify_token: Token for webhook verification
        api_version: Facebook Graph API version
        base_url: Base URL for API calls
    
    Example:
        >>> service = WhatsAppService()
        >>> service.send_message("919876543210", "Hello!")
    """
    
    def __init__(self):
        """
        Initialize WhatsApp service with configuration from config module.
        """
        self.token = config.whatsapp.token
        self.phone_number_id = config.whatsapp.phone_number_id
        self.verify_token = config.whatsapp.verify_token
        self.api_version = config.whatsapp.api_version
        self.base_url = f"https://graph.facebook.com/{self.api_version}"
    
    # =========================================================================
    # CONFIGURATION CHECKS
    # =========================================================================
    
    def is_configured(self) -> bool:
        """
        Check if WhatsApp service is properly configured.
        
        Returns:
            bool: True if token and phone_number_id are set
        """
        return bool(self.token and self.phone_number_id)
    
    def get_missing_config(self) -> List[str]:
        """
        Get list of missing configuration items.
        
        Returns:
            List[str]: Names of missing config variables
        """
        missing = []
        if not self.token:
            missing.append("WHATSAPP_TOKEN")
        if not self.phone_number_id:
            missing.append("WHATSAPP_PHONE_NUMBER_ID")
        return missing
    
    # =========================================================================
    # SEND MESSAGE
    # =========================================================================
    
    def send_message(self, to_phone_number: str, message_text: str) -> Dict[str, Any]:
        """
        Send a text message via WhatsApp Cloud API.
        
        Args:
            to_phone_number: Recipient's phone number with country code
                            (e.g., "919876543210" for India)
            message_text: The message content to send
        
        Returns:
            Dict[str, Any]: API response with message details
        
        Raises:
            WhatsAppError: If the API request fails
        
        Example:
            >>> response = service.send_message("919876543210", "Hello!")
            >>> print(response['messages'][0]['id'])
        """
        url = f"{self.base_url}/{self.phone_number_id}/messages"
        
        headers = {
            'Authorization': f'Bearer {self.token}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_phone_number,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": message_text
            }
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()
            logger.info(f"✅ Message sent to {to_phone_number}")
            return response.json()
            
        except requests.exceptions.RequestException as e:
            error_msg = str(e)
            if hasattr(e, 'response') and e.response is not None:
                error_msg = f"{e}: {e.response.text}"
            logger.error(f"❌ Error sending WhatsApp message: {error_msg}")
            raise WhatsAppError(f"Failed to send message: {error_msg}")
    
    # =========================================================================
    # WEBHOOK HANDLING
    # =========================================================================
    
    def verify_webhook(self, mode: str, token: str, challenge: str) -> tuple:
        """
        Verify a webhook subscription request from Meta.
        
        Called when Meta sends a GET request to verify the webhook
        endpoint during initial setup.
        
        Args:
            mode: The hub.mode parameter (should be 'subscribe')
            token: The hub.verify_token (must match our verify_token)
            challenge: The hub.challenge to return if valid
        
        Returns:
            tuple: (is_valid: bool, response: str)
                   If valid, response is the challenge to return
                   If invalid, response is an error message
        
        Example:
            >>> is_valid, response = service.verify_webhook(
            ...     mode='subscribe',
            ...     token='my_token',
            ...     challenge='abc123'
            ... )
        """
        if mode == 'subscribe' and token == self.verify_token:
            logger.info("✅ Webhook verified successfully")
            return True, challenge
        else:
            logger.warning("❌ Webhook verification failed")
            return False, "Verification failed"
    
    def parse_webhook_payload(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse incoming webhook payload to extract messages.
        
        Extracts all messages from the webhook payload, handling
        different message types (text, image, document, etc.)
        
        Args:
            data: Raw webhook JSON payload from Meta
        
        Returns:
            List[Dict]: List of parsed messages, each containing:
                - from_number: Sender's phone number
                - message_type: Type (text, image, document, etc.)
                - body: Message content (for text messages)
                - message_id: Unique message identifier
                - timestamp: Message timestamp
        
        Example:
            >>> messages = service.parse_webhook_payload(webhook_data)
            >>> for msg in messages:
            ...     if msg['message_type'] == 'text':
            ...         print(f"From {msg['from_number']}: {msg['body']}")
        """
        messages = []
        
        # Verify this is a WhatsApp business account notification
        if data.get('object') != 'whatsapp_business_account':
            return messages
        
        # Navigate through the nested structure
        for entry in data.get('entry', []):
            for change in entry.get('changes', []):
                value = change.get('value', {})
                
                # Skip if no messages
                if 'messages' not in value:
                    continue
                
                # Process each message
                for msg in value['messages']:
                    parsed = {
                        'from_number': msg.get('from'),
                        'message_type': msg.get('type'),
                        'message_id': msg.get('id'),
                        'timestamp': msg.get('timestamp'),
                        'body': None
                    }
                    
                    # Extract content based on message type
                    msg_type = msg.get('type')
                    
                    if msg_type == 'text':
                        parsed['body'] = msg.get('text', {}).get('body', '')
                    
                    elif msg_type == 'image':
                        parsed['media_id'] = msg.get('image', {}).get('id')
                        parsed['caption'] = msg.get('image', {}).get('caption', '')
                    
                    elif msg_type == 'document':
                        parsed['media_id'] = msg.get('document', {}).get('id')
                        parsed['filename'] = msg.get('document', {}).get('filename')
                    
                    messages.append(parsed)
        
        return messages


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_whatsapp_service: Optional[WhatsAppService] = None


def get_whatsapp_service() -> WhatsAppService:
    """
    Get the singleton WhatsApp service instance.
    
    Returns:
        WhatsAppService: Shared service instance
    
    Example:
        >>> wa = get_whatsapp_service()
        >>> wa.send_message("123456789", "Hello!")
    """
    global _whatsapp_service
    if _whatsapp_service is None:
        _whatsapp_service = WhatsAppService()
    return _whatsapp_service