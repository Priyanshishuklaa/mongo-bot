"""
Routes Module
=============

This module defines all Flask routes (endpoints) for the application.

Routes are organized into:
- Webhook routes: WhatsApp webhook handling
- API routes: REST API for testing and management
- Health routes: Health checks and diagnostics

Usage:
    from routes import register_routes
    
    app = Flask(__name__)
    register_routes(app)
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

# Module logger
logger = get_logger(__name__)

# Create blueprints for organizing routes
webhook_bp = Blueprint('webhook', __name__)
api_bp = Blueprint('api', __name__)
health_bp = Blueprint('health', __name__)


# =============================================================================
# WEBHOOK ROUTES - WhatsApp Integration
# =============================================================================

@webhook_bp.route('/webhook', methods=['GET'])
def verify_webhook():
    """
    Handle WhatsApp webhook verification (GET request).
    
    Meta sends this request to verify the webhook during setup.
    We must return the challenge if the verify_token matches.
    
    Query Parameters:
        hub.mode: Should be 'subscribe'
        hub.verify_token: Must match our VERIFY_TOKEN
        hub.challenge: String to return if valid
    
    Returns:
        200 with challenge if valid, 403 if invalid
    """
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    
    wa_service = get_whatsapp_service()
    is_valid, response = wa_service.verify_webhook(mode, token, challenge)
    
    if is_valid:
        return response, 200
    else:
        return jsonify({"error": response}), 403


@webhook_bp.route('/webhook', methods=['POST'])
def handle_webhook():
    """
    Handle incoming WhatsApp messages (POST request).
    
    This is the main endpoint receiving all WhatsApp messages.
    It parses the webhook, processes messages, and sends responses.
    
    Returns:
        200 on success, 500 on error
    """
    try:
        data = request.get_json()
        logger.info("📨 Received webhook data")
        
        wa_service = get_whatsapp_service()
        session_manager = get_session_manager()
        
        # Parse messages from webhook payload
        messages = wa_service.parse_webhook_payload(data)
        
        for msg in messages:
            from_number = msg['from_number']
            message_type = msg['message_type']
            
            if message_type == 'text':
                # Handle text message
                user_message = msg['body'] or ''
                logger.info(f"💬 Message from {from_number}: {user_message[:50]}...")
                
                _process_text_message(
                    from_number=from_number,
                    message=user_message,
                    wa_service=wa_service,
                    session_manager=session_manager
                )
            else:
                # Non-text message - inform user
                logger.info(f"📎 Non-text message type: {message_type}")
                wa_service.send_message(
                    from_number,
                    "Sorry, I can only process text messages. Please type your question."
                )
        
        return jsonify({"status": "success"}), 200
    
    except Exception as e:
        logger.error(f"❌ Webhook error: {e}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500


def _process_text_message(from_number: str, message: str, wa_service, session_manager) -> None:
    """
    Process a text message from a user.
    
    Handles special commands (clear, help, schema) and regular queries.
    
    Args:
        from_number: Sender's phone number
        message: Message content
        wa_service: WhatsApp service instance
        session_manager: Session manager instance
    """
    message_lower = message.lower().strip()
    
    # ----- Special Commands -----
    
    # Clear/Reset session
    if message_lower in ['clear', 'reset', 'restart']:
        session_manager.clear_session(from_number)
        wa_service.send_message(
            from_number,
            format_success_message("Session cleared! Starting fresh conversation.")
        )
        return
    
    # Help command
    if message_lower in ['help', '?']:
        wa_service.send_message(from_number, format_help_message())
        return
    
    # Schema command
    if message_lower == 'schema':
        try:
            bot = get_chatbot()
            wa_service.send_message(
                from_number,
                format_schema_message(bot.schema_text)
            )
        except ChatbotError as e:
            wa_service.send_message(from_number, f"❌ Error: {e}")
        return
    
    # ----- Regular Query -----
    
    try:
        # Get chatbot
        bot = get_chatbot()
        
        # Get or create session
        thread_id = session_manager.get_or_create_session(from_number)
        
        # Generate response
        response = bot.chat(message, thread_id=thread_id)
        logger.info(f"🤖 Response generated for {from_number}")
        
        # Format and send
        wa_service.send_message(
            from_number,
            format_for_whatsapp(response)
        )
        
    except ChatbotError as e:
        logger.error(f"❌ Chatbot error: {e}")
        wa_service.send_message(
            from_number,
            "Sorry, I encountered an error. Please try again or rephrase your question."
        )
    except WhatsAppError as e:
        logger.error(f"❌ WhatsApp error: {e}")
        # Can't send message if WhatsApp is failing
    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}", exc_info=True)
        try:
            wa_service.send_message(from_number, "Sorry, something went wrong.")
        except:
            pass


# =============================================================================
# API ROUTES - Testing & Management
# =============================================================================

@api_bp.route('/chat', methods=['POST'])
def test_chat():
    """
    Test chatbot directly without WhatsApp.
    
    Request JSON:
        {"query": "Show all customers", "thread_id": "optional_id"}
    
    Returns:
        JSON with query and response
    """
    data = request.get_json()
    query = data.get('query')
    thread_id = data.get('thread_id', 'test_session')
    
    if not query:
        return jsonify({"error": "query is required"}), 400
    
    try:
        bot = get_chatbot()
        response = bot.chat(query, thread_id=thread_id)
        
        return jsonify({
            "status": "success",
            "query": query,
            "thread_id": thread_id,
            "response": response
        }), 200
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        return jsonify({"error": str(e)}), 500


@api_bp.route('/test', methods=['POST'])
def test_send_message():
    """
    Test WhatsApp message sending directly.
    
    Request JSON:
        {"phone_number": "919876543210", "message": "Test message"}
    
    Returns:
        JSON with API response
    """
    data = request.get_json()
    phone_number = data.get('phone_number')
    message = data.get('message')
    
    if not phone_number or not message:
        return jsonify({"error": "phone_number and message required"}), 400
    
    try:
        wa_service = get_whatsapp_service()
        result = wa_service.send_message(phone_number, message)
        return jsonify({"status": "success", "result": result}), 200
    except WhatsAppError as e:
        return jsonify({"error": str(e)}), 500


@api_bp.route('/schema', methods=['GET'])
def get_schema():
    """
    Get the discovered database schema.
    
    Returns:
        JSON with database name, schema text, and collections
    """
    try:
        bot = get_chatbot()
        return jsonify({
            'database': config.mongodb.database_name,
            'schema': bot.schema_text,
            'collections': bot.schema_manager.collection_list
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/stats', methods=['GET'])
def get_stats():
    """
    Get service statistics.
    
    Returns:
        JSON with database info, session counts, and config
    """
    try:
        bot = get_chatbot()
        session_manager = get_session_manager()
        
        return jsonify({
            'service': 'WhatsApp MongoDB ReAct Chatbot',
            'database': config.mongodb.database_name,
            'collections': bot.schema_manager.collection_list,
            'total_collections': len(bot.schema_manager.collection_list),
            'max_query_attempts': config.agent.max_attempts,
            'sessions': session_manager.get_all_sessions_summary(),
            'timestamp': datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/sessions', methods=['GET'])
def get_sessions():
    """Get all active sessions."""
    session_manager = get_session_manager()
    return jsonify(session_manager.get_all_sessions_summary()), 200


@api_bp.route('/sessions/<phone_number>', methods=['DELETE'])
def clear_session(phone_number: str):
    """
    Clear session for a specific user.
    
    Args:
        phone_number: User's phone number (URL parameter)
    """
    session_manager = get_session_manager()
    
    if session_manager.clear_session(phone_number):
        return jsonify({
            "status": "success",
            "message": f"Session cleared for {phone_number}"
        }), 200
    else:
        return jsonify({
            "status": "not_found",
            "message": "No active session found"
        }), 404


# =============================================================================
# HEALTH ROUTES - Monitoring & Diagnostics
# =============================================================================

@health_bp.route('/health', methods=['GET'])
def health_check():
    """
    Full health check endpoint.
    
    Verifies chatbot initialization and database connection.
    
    Returns:
        200 if healthy, 503 if unhealthy
    """
    try:
        bot = get_chatbot()
        bot.mongo_client.admin.command('ping')
        session_manager = get_session_manager()
        
        return jsonify({
            "status": "healthy",
            "service": "WhatsApp MongoDB ReAct Chatbot",
            "chatbot": "initialized",
            "database": "connected",
            "database_name": config.mongodb.database_name,
            "collections": len(bot.schema_manager.collection_list),
            "active_sessions": session_manager.get_active_session_count(),
            "max_query_attempts": config.agent.max_attempts,
            "whatsapp_configured": config.is_whatsapp_configured(),
            "timestamp": datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 503


@health_bp.route('/ready', methods=['GET'])
def readiness_check():
    """Simple readiness probe."""
    return jsonify({"status": "ready"}), 200


@health_bp.route('/live', methods=['GET'])
def liveness_check():
    """Simple liveness probe."""
    return jsonify({"status": "alive"}), 200


# =============================================================================
# ROUTE REGISTRATION
# =============================================================================

def register_routes(app: Flask) -> None:
    """
    Register all route blueprints with Flask app.
    
    Args:
        app: Flask application instance
    
    Example:
        >>> app = Flask(__name__)
        >>> register_routes(app)
    """
    app.register_blueprint(webhook_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(health_bp)
    logger.info("✅ All routes registered")