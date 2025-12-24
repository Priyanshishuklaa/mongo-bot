"""
Routes Module
=============

Defines all Flask routes (endpoints) for the application.
"""

from datetime import datetime
from flask import Blueprint, request, jsonify, Flask

from services.whatsapp_service import get_whatsapp_service, WhatsAppError
from services.session_manager import get_session_manager
from services.chatbot_service import get_chatbot, ChatbotError
from utils.message_formatter import (
    format_for_whatsapp,
    format_schema_message,
    format_help_message,
    format_success_message
)
from utils.logger import get_logger
from config import config

logger = get_logger(__name__)

# Create blueprints
webhook_bp = Blueprint('webhook', __name__)
api_bp = Blueprint('api', __name__)
health_bp = Blueprint('health', __name__)


# =============================================================================
# WEBHOOK ROUTES
# =============================================================================

@webhook_bp.route('/webhook', methods=['GET'])
def verify_webhook():
    """Handle WhatsApp webhook verification."""
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    
    wa_service = get_whatsapp_service()
    is_valid, response = wa_service.verify_webhook(mode, token, challenge)
    
    if is_valid:
        return response, 200
    return jsonify({"error": response}), 403


@webhook_bp.route('/webhook', methods=['POST'])
def handle_webhook():
    """Handle incoming WhatsApp messages."""
    try:
        data = request.get_json()
        logger.info("📨 Received webhook")
        
        wa_service = get_whatsapp_service()
        session_manager = get_session_manager()
        
        messages = wa_service.parse_webhook_payload(data)
        
        for msg in messages:
            from_number = msg['from_number']
            
            if msg['message_type'] == 'text':
                user_message = msg['body'] or ''
                logger.info(f"💬 From {from_number}: {user_message[:50]}...")
                
                _process_text_message(from_number, user_message, wa_service, session_manager)
            else:
                wa_service.send_message(from_number, "Sorry, I can only process text messages.")
        
        return jsonify({"status": "success"}), 200
    
    except Exception as e:
        logger.error(f"❌ Webhook error: {e}")
        return jsonify({"status": "error"}), 500


def _process_text_message(from_number, message, wa_service, session_manager):
    """Process a text message from a user."""
    message_lower = message.lower().strip()
    
    # Special commands
    if message_lower in ['clear', 'reset', 'restart']:
        session_manager.clear_session(from_number)
        wa_service.send_message(from_number, format_success_message("Session cleared!"))
        return
    
    if message_lower in ['help', '?']:
        wa_service.send_message(from_number, format_help_message())
        return
    
    if message_lower == 'schema':
        try:
            bot = get_chatbot()
            wa_service.send_message(from_number, format_schema_message(bot.schema_text))
        except ChatbotError as e:
            wa_service.send_message(from_number, f"❌ Error: {e}")
        return
    
    # Regular query
    try:
        bot = get_chatbot()
        thread_id = session_manager.get_or_create_session(from_number)
        response = bot.chat(message, thread_id=thread_id)
        wa_service.send_message(from_number, format_for_whatsapp(response))
    except Exception as e:
        logger.error(f"❌ Error: {e}")
        wa_service.send_message(from_number, "Sorry, something went wrong. Please try again.")


# =============================================================================
# API ROUTES
# =============================================================================

@api_bp.route('/chat', methods=['POST'])
def test_chat():
    """Test chatbot directly without WhatsApp."""
    data = request.get_json()
    query = data.get('query')
    thread_id = data.get('thread_id', 'test_session')
    
    if not query:
        return jsonify({"error": "query is required"}), 400
    
    try:
        bot = get_chatbot()
        response = bot.chat(query, thread_id=thread_id)
        return jsonify({"status": "success", "query": query, "response": response}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@api_bp.route('/schema', methods=['GET'])
def get_schema():
    """Get the database schema."""
    try:
        bot = get_chatbot()
        return jsonify({
            'database': config.mongodb.database_name,
            'schema': bot.schema_text,
            'collections': bot.schema.collection_list
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/sessions', methods=['GET'])
def get_sessions():
    """Get all active sessions."""
    return jsonify(get_session_manager().get_all_sessions_summary()), 200


# =============================================================================
# HEALTH ROUTES
# =============================================================================

@health_bp.route('/health', methods=['GET'])
def health_check():
    """Full health check endpoint."""
    try:
        bot = get_chatbot()
        bot.mongo_client.admin.command('ping')
        
        return jsonify({
            "status": "healthy",
            "database": config.mongodb.database_name,
            "collections": len(bot.schema.collection_list),
            "timestamp": datetime.now().isoformat()
        }), 200
    except Exception as e:
        return jsonify({"status": "unhealthy", "error": str(e)}), 503


@health_bp.route('/ready', methods=['GET'])
def readiness_check():
    """Simple readiness probe."""
    return jsonify({"status": "ready"}), 200


# =============================================================================
# REGISTER ROUTES FUNCTION
# =============================================================================

def register_routes(app: Flask) -> None:
    """
    Register all route blueprints with Flask app.
    
    Args:
        app: Flask application instance
    """
    app.register_blueprint(webhook_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(health_bp)
    logger.info("✅ Routes registered")