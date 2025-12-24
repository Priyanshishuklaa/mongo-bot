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
    
    def __init__(self):
        self.token = config.whatsapp.token
        self.phone_number_id = config.whatsapp.phone_number_id
        self.verify_token = config.whatsapp.verify_token
        self.api_version = config.whatsapp.api_version
        self.base_url = f"https://graph.facebook.com/{self.api_version}"
    
    def is_configured(self) -> bool:
        """Check if WhatsApp service is properly configured."""
        return bool(self.token and self.phone_number_id)
    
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
        """Parse incoming webhook payload to extract messages."""
        messages = []
        
        if data.get('object') != 'whatsapp_business_account':
            return messages
        
        for entry in data.get('entry', []):
            for change in entry.get('changes', []):
                value = change.get('value', {})
                
                if 'messages' not in value:
                    continue
                
                for msg in value['messages']:
                    parsed = {
                        'from_number': msg.get('from'),
                        'message_type': msg.get('type'),
                        'message_id': msg.get('id'),
                        'timestamp': msg.get('timestamp'),
                        'body': None
                    }
                    
                    if msg.get('type') == 'text':
                        parsed['body'] = msg.get('text', {}).get('body', '')
                    
                    messages.append(parsed)
        
        return messages


_whatsapp_service: Optional[WhatsAppService] = None


def get_whatsapp_service() -> WhatsAppService:
    """Get the singleton WhatsApp service instance."""
    global _whatsapp_service
    if _whatsapp_service is None:
        _whatsapp_service = WhatsAppService()
    return _whatsapp_service