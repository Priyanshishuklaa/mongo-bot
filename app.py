"""
WhatsApp Integration with MongoDB ReAct Chatbot
Combines WhatsApp webhook handling with self-correcting MongoDB Chatbot
"""

import os
import uuid
import logging
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from dotenv import load_dotenv

# Import your MongoDB chatbot (works with both class names)
from chat_4 import MongoDBChatbot  # This is now an alias for ReActMongoAgent

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'your-secret-key-change-this')
CORS(app)

# ============================================================================
# CONFIGURATION
# ============================================================================

# WhatsApp Configuration
WHATSAPP_TOKEN = os.getenv('WHATSAPP_TOKEN')
WHATSAPP_PHONE_NUMBER_ID = os.getenv('WHATSAPP_PHONE_NUMBER_ID', '863358323523381')
VERIFY_TOKEN = os.getenv('VERIFY_TOKEN', 'your_custom_verify_token_12345')

# MongoDB Chatbot instance
chatbot = None
user_sessions = {}  # Track user sessions: {phone_number: thread_id}

# ============================================================================
# CHATBOT INITIALIZATION
# ============================================================================

def get_chatbot():
    """Get or initialize MongoDB chatbot instance"""
    global chatbot
    if chatbot is None:
        try:
            logger.info("🤖 Initializing MongoDB ReAct Chatbot...")
            chatbot = MongoDBChatbot()
            logger.info("✅ MongoDB Chatbot initialized successfully")
        except Exception as e:
            logger.error(f"❌ Failed to initialize chatbot: {e}")
            raise
    return chatbot


def get_user_session(phone_number):
    """Get or create a session for a user"""
    if phone_number not in user_sessions:
        thread_id = f"whatsapp_{phone_number}_{uuid.uuid4().hex[:8]}"
        user_sessions[phone_number] = {
            'thread_id': thread_id,
            'created_at': datetime.now(),
            'message_count': 0
        }
        logger.info(f"📱 New session created for {phone_number}")
    
    user_sessions[phone_number]['message_count'] += 1
    return user_sessions[phone_number]['thread_id']


# ============================================================================
# WHATSAPP MESSAGING
# ============================================================================

def send_whatsapp_message(to_phone_number, message_text):
    """Send a message via WhatsApp Cloud API"""
    url = f"https://graph.facebook.com/v22.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    
    headers = {
        'Authorization': f'Bearer {WHATSAPP_TOKEN}',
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
        logger.error(f"❌ Error sending WhatsApp message: {e}")
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Response: {e.response.text}")
        raise


def format_message_for_whatsapp(message):
    """
    Format chatbot response for WhatsApp:
    - Clean up markdown
    - Proper spacing
    - Handle long messages
    """
    if not message:
        return "⚠️ Sorry, no data found for your request."

    # Basic cleanup
    message = message.replace("**", "*")
    message = message.replace("```", "")
    message = message.replace("  ", " ")
    
    # Clean up separator lines
    message = message.replace("━━━", "───")
    
    # Limit WhatsApp message size (max 4096 chars)
    if len(message) > 4000:
        message = (
            message[:3800]
            + "\n\n⚠️ *Message shortened*\n"
              "Please ask for fewer records or apply filters."
        )

    # Add friendly footer
    if not message.endswith("?"):
        message += "\n\n👉 Feel free to ask more questions!"

    return message


# ============================================================================
# WHATSAPP WEBHOOK ROUTES
# ============================================================================

@app.route('/webhook', methods=['GET'])
def verify_webhook():
    """Verify webhook for WhatsApp"""
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    
    if mode == 'subscribe' and token == VERIFY_TOKEN:
        logger.info("✅ Webhook verified successfully")
        return challenge, 200
    else:
        logger.warning("❌ Webhook verification failed")
        return jsonify({"error": "Verification failed"}), 403


@app.route('/webhook', methods=['POST'])
def webhook():
    """Handle incoming WhatsApp messages"""
    try:
        data = request.get_json()
        logger.info(f"📨 Received webhook data")
        
        # Check if this is a message notification
        if data.get('object') == 'whatsapp_business_account':
            for entry in data.get('entry', []):
                for change in entry.get('changes', []):
                    value = change.get('value', {})
                    
                    # Process messages
                    if 'messages' in value:
                        for message in value['messages']:
                            # Extract message details
                            from_number = message.get('from')
                            message_type = message.get('type')
                            
                            # Handle text messages
                            if message_type == 'text':
                                user_message = message.get('text', {}).get('body', '')
                                logger.info(f"💬 Message from {from_number}: {user_message[:50]}...")
                                
                                # Handle special commands
                                if user_message.lower() in ['clear', 'reset', 'restart']:
                                    if from_number in user_sessions:
                                        del user_sessions[from_number]
                                    send_whatsapp_message(
                                        from_number,
                                        "✅ Session cleared! Starting a fresh conversation."
                                    )
                                    continue
                                
                                if user_message.lower() == 'schema':
                                    bot = get_chatbot()
                                    schema_text = bot.schema_text[:3900]  # Limit for WhatsApp
                                    send_whatsapp_message(from_number, f"📋 *Database Schema:*\n\n{schema_text}")
                                    continue
                                
                                # Get MongoDB chatbot
                                bot = get_chatbot()
                                
                                # Get user session
                                thread_id = get_user_session(from_number)
                                
                                # Generate response using MongoDB chatbot
                                try:
                                    chatbot_response = bot.chat(user_message, thread_id=thread_id)
                                    logger.info(f"🤖 Generated response for {from_number}")
                                    
                                    # Format for WhatsApp
                                    formatted_response = format_message_for_whatsapp(chatbot_response)
                                    
                                    # Send response
                                    send_whatsapp_message(from_number, formatted_response)
                                    
                                except Exception as e:
                                    logger.error(f"❌ Error generating chatbot response: {e}")
                                    send_whatsapp_message(
                                        from_number,
                                        "Sorry, I encountered an error processing your request. Please try again or rephrase your question."
                                    )
                            
                            else:
                                logger.info(f"📎 Non-text message type: {message_type}")
                                send_whatsapp_message(
                                    from_number,
                                    "Sorry, I can only respond to text messages at the moment. Please send your question as text."
                                )
        
        return jsonify({"status": "success"}), 200
    
    except Exception as e:
        logger.error(f"❌ Error processing webhook: {e}", exc_info=True)
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================================
# HEALTH & TEST ENDPOINTS
# ============================================================================

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    try:
        bot = get_chatbot()
        
        # Check MongoDB connection
        bot.mongo_client.admin.command('ping')
        
        return jsonify({
            "status": "healthy",
            "service": "WhatsApp MongoDB ReAct Chatbot",
            "chatbot": "initialized",
            "database": "connected",
            "database_name": bot.config.DATABASE_NAME,
            "collections": len(bot.schema_manager.collection_list),
            "active_sessions": len(user_sessions),
            "max_query_attempts": bot.config.MAX_ATTEMPTS,
            "timestamp": datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 503


@app.route('/test', methods=['POST'])
def test_send_message():
    """Test endpoint to send a message"""
    data = request.get_json()
    phone_number = data.get('phone_number')
    message = data.get('message')
    
    if not phone_number or not message:
        return jsonify({"error": "phone_number and message are required"}), 400
    
    try:
        result = send_whatsapp_message(phone_number, message)
        return jsonify({"status": "success", "result": result}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/chat', methods=['POST'])
def test_chat():
    """Test endpoint to chat directly (without WhatsApp)"""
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
            "response": response
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/stats', methods=['GET'])
def get_stats():
    """Get chatbot and session statistics"""
    try:
        bot = get_chatbot()
        
        stats = {
            'service': 'WhatsApp MongoDB ReAct Chatbot',
            'database': bot.config.DATABASE_NAME,
            'collections': bot.schema_manager.collection_list,
            'total_collections': len(bot.schema_manager.collection_list),
            'max_query_attempts': bot.config.MAX_ATTEMPTS,
            'active_whatsapp_sessions': len(user_sessions),
            'total_messages_processed': sum(s['message_count'] for s in user_sessions.values()),
            'timestamp': datetime.now().isoformat()
        }
        
        return jsonify(stats), 200
        
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/schema', methods=['GET'])
def get_schema():
    """Get the discovered database schema"""
    try:
        bot = get_chatbot()
        return jsonify({
            'database': bot.config.DATABASE_NAME,
            'schema': bot.schema_text,
            'collections': bot.schema_manager.collection_list
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/clear_session/<phone_number>', methods=['POST'])
def clear_user_session(phone_number):
    """Clear session for a specific user (admin endpoint)"""
    if phone_number in user_sessions:
        del user_sessions[phone_number]
        return jsonify({"status": "success", "message": f"Session cleared for {phone_number}"}), 200
    return jsonify({"status": "not_found", "message": "No active session found"}), 404


# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == '__main__':
    print("\n" + "=" * 80)
    print("🤖 WHATSAPP MONGODB REACT CHATBOT SERVER")
    print("   Self-correcting query generation with up to 5 attempts")
    print("=" * 80)
    
    # Verify environment variables
    missing_vars = []
    if not WHATSAPP_TOKEN:
        missing_vars.append("WHATSAPP_TOKEN")
    if not WHATSAPP_PHONE_NUMBER_ID:
        missing_vars.append("WHATSAPP_PHONE_NUMBER_ID")
    
    if missing_vars:
        logger.warning(f"⚠️ Missing WhatsApp variables: {', '.join(missing_vars)}")
        print(f"\n⚠️ Missing: {', '.join(missing_vars)}")
        print("WhatsApp integration will not work without these.")
        print("You can still use the /chat endpoint for testing.\n")
    
    try:
        # Initialize chatbot on startup
        print("\n📦 Initializing MongoDB ReAct Chatbot...")
        bot = get_chatbot()
        print(f"✅ Chatbot ready!")
        print(f"📊 Database: {bot.config.DATABASE_NAME}")
        print(f"📚 Collections: {len(bot.schema_manager.collection_list)}")
        print(f"🔄 Max query attempts: {bot.config.MAX_ATTEMPTS}")
        
        print("\n" + "=" * 80)
        print("🌐 Starting Server...")
        print("=" * 80)
        
        port = int(os.getenv('PORT', 5000))
        print(f"\n✨ Server running on port: {port}")
        print(f"\n📍 Endpoints:")
        print(f"   🔗 Webhook:      POST http://localhost:{port}/webhook")
        print(f"   💬 Test Chat:    POST http://localhost:{port}/chat")
        print(f"   ❤️  Health:       GET http://localhost:{port}/health")
        print(f"   📊 Stats:        GET http://localhost:{port}/stats")
        print(f"   📋 Schema:       GET http://localhost:{port}/schema")
        
        print("\n💡 Test the chatbot locally:")
        print(f'   curl -X POST http://localhost:{port}/chat \\')
        print(f'     -H "Content-Type: application/json" \\')
        print(f'     -d \'{{"query": "show all customers"}}\'')
        
        print("\n💡 Press Ctrl+C to stop the server\n")
        
        # Run Flask app
        app.run(
            host='0.0.0.0',
            port=port,
            debug=False
        )
        
    except KeyboardInterrupt:
        print("\n\n👋 Shutting down gracefully...")
    except Exception as e:
        logger.error(f"❌ Failed to start server: {e}", exc_info=True)
        print(f"\n❌ Startup failed: {e}")
        print("\nTroubleshooting:")
        print("1. Check MongoDB connection string in .env")
        print("2. Verify Azure OpenAI credentials in .env")
        print("3. Ensure all dependencies are installed")