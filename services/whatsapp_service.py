"""
WhatsApp Service Module
=======================

Handles all WhatsApp Business API interactions.
"""

import requests
from typing import Dict, Any, List, Optional

from config import config
from utils.logger import get_logger

logger = get_logger(__name__)


class WhatsAppError(Exception):
    """Custom exception for WhatsApp API errors."""
    pass


class WhatsAppService:
    """Service class for WhatsApp Business API interactions."""
    
    # Store processed message IDs to prevent duplicates
    _processed_messages: set = set()
    _max_processed_cache = 1000  # Max messages to remember
    
    def __init__(self):
        self.token = config.whatsapp.token
        self.phone_number_id = config.whatsapp.phone_number_id
        self.verify_token = config.whatsapp.verify_token
        self.api_version = config.whatsapp.api_version
        self.base_url = f"https://graph.facebook.com/{self.api_version}"
    
    def is_configured(self) -> bool:
        """Check if WhatsApp service is properly configured."""
        return bool(self.token and self.phone_number_id)
    
    def _is_duplicate_message(self, message_id: str) -> bool:
        """Check if message was already processed."""
        if message_id in self._processed_messages:
            logger.debug(f"Duplicate message ignored: {message_id}")
            return True
        
        # Add to processed set
        self._processed_messages.add(message_id)
        
        # Cleanup old entries if too many
        if len(self._processed_messages) > self._max_processed_cache:
            # Remove oldest half
            to_remove = list(self._processed_messages)[:self._max_processed_cache // 2]
            for msg_id in to_remove:
                self._processed_messages.discard(msg_id)
        
        return False
    
    def send_message(self, to_phone_number: str, message_text: str) -> Dict[str, Any]:
        """Send a text message via WhatsApp Cloud API."""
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
            "text": {"preview_url": False, "body": message_text}
        }
        
        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()
            logger.info(f"✅ Message sent to {to_phone_number}")
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Error sending message: {e}")
            raise WhatsAppError(f"Failed to send message: {e}")
    
    def verify_webhook(self, mode: str, token: str, challenge: str) -> tuple:
        """Verify a webhook subscription request from Meta."""
        if mode == 'subscribe' and token == self.verify_token:
            logger.info("✅ Webhook verified")
            return True, challenge
        logger.warning("❌ Webhook verification failed")
        return False, "Verification failed"
    
    def parse_webhook_payload(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse incoming webhook payload to extract messages.
        
        Filters out:
        - Status updates (delivered, read, sent)
        - Empty messages
        - Non-text messages (unless specifically handled)
        """
        messages = []
        
        # Validate it's from WhatsApp Business
        if data.get('object') != 'whatsapp_business_account':
            logger.debug("Ignoring non-WhatsApp payload")
            return messages
        
        for entry in data.get('entry', []):
            for change in entry.get('changes', []):
                value = change.get('value', {})
                
                # IGNORE STATUS UPDATES (delivered, read, sent, failed)
                if 'statuses' in value:
                    logger.debug(f"Ignoring status update: {value.get('statuses', [])}")
                    continue
                
                # Only process if 'messages' key exists
                if 'messages' not in value:
                    logger.debug("No messages in payload, ignoring")
                    continue
                
                # Get metadata to check it's not from our own number
                metadata = value.get('metadata', {})
                our_phone_id = metadata.get('phone_number_id')
                
                for msg in value['messages']:
                    msg_type = msg.get('type')
                    from_number = msg.get('from')
                    msg_id = msg.get('id')
                    
                    # Skip if no sender (shouldn't happen but safety check)
                    if not from_number:
                        logger.debug("Ignoring message with no sender")
                        continue
                    
                    # Skip if message ID is missing
                    if not msg_id:
                        logger.debug("Ignoring message with no ID")
                        continue
                    
                    # Skip duplicate messages
                    if self._is_duplicate_message(msg_id):
                        continue
                    
                    parsed = {
                        'from_number': from_number,
                        'message_type': msg_type,
                        'message_id': msg_id,
                        'timestamp': msg.get('timestamp'),
                        'body': None
                    }
                    
                    # Handle text messages
                    if msg_type == 'text':
                        body = msg.get('text', {}).get('body', '').strip()
                        
                        # Skip empty messages
                        if not body:
                            logger.debug("Ignoring empty text message")
                            continue
                        
                        parsed['body'] = body
                        messages.append(parsed)
                        logger.info(f"📩 Message from {from_number}: {body[:50]}...")
                    
                    # Handle other message types (image, audio, etc.)
                    elif msg_type in ['image', 'audio', 'video', 'document', 'sticker']:
                        parsed['body'] = f"[{msg_type.upper()}]"
                        messages.append(parsed)
                        logger.info(f"📩 {msg_type.title()} from {from_number}")
                    
                    # Ignore other types (reaction, etc.)
                    else:
                        logger.debug(f"Ignoring message type: {msg_type}")
        
        logger.info(f"📨 Parsed {len(messages)} valid message(s)")
        return messages


_whatsapp_service: Optional[WhatsAppService] = None


def get_whatsapp_service() -> WhatsAppService:
    """Get the singleton WhatsApp service instance."""
    global _whatsapp_service
    if _whatsapp_service is None:
        _whatsapp_service = WhatsAppService()
    return _whatsapp_service