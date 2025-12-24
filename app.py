"""
MongoDB ReAct Chatbot - Main Application
========================================

Main entry point for the WhatsApp MongoDB ReAct Chatbot.

Usage:
    python app.py
"""

import sys
from flask import Flask
from flask_cors import CORS

from config import config
from routes import register_routes
from services.chatbot_service import get_chatbot, ChatbotError
from utils.logger import setup_logging, get_logger


def create_app() -> Flask:
    """Create and configure the Flask application."""
    setup_logging()
    logger = get_logger(__name__)
    
    app = Flask(__name__)
    app.secret_key = config.server.secret_key
    CORS(app)
    register_routes(app)
    
    logger.info("✅ Flask app created")
    return app


def print_banner():
    """Print startup banner."""
    print("\n" + "=" * 60)
    print("🤖 WHATSAPP MONGODB REACT CHATBOT")
    print("   Natural language to MongoDB queries")
    print("=" * 60)


def validate_config() -> bool:
    """Validate required configuration."""
    errors = config.validate()
    if errors:
        print("\n❌ Configuration Errors:")
        for error in errors:
            print(f"   • {error}")
        return False
    return True


def initialize_chatbot() -> bool:
    """Initialize chatbot on startup."""
    try:
        print("\n📦 Initializing chatbot...")
        bot = get_chatbot()
        print(f"✅ Ready! Database: {config.mongodb.database_name}")
        print(f"   Collections: {len(bot.schema.collection_list)}")
        return True
    except ChatbotError as e:
        print(f"\n❌ Failed: {e}")
        return False


app = create_app()


def main():
    """Main entry point."""
    logger = get_logger(__name__)
    
    print_banner()
    
    if not validate_config():
        sys.exit(1)
    
    if not initialize_chatbot():
        sys.exit(1)
    
    port = config.server.port
    
    print("\n" + "=" * 60)
    print(f"🌐 Server running on http://localhost:{port}")
    print("=" * 60)
    print(f"\n📍 Endpoints:")
    print(f"   POST /webhook  - WhatsApp webhook")
    print(f"   POST /chat     - Test chatbot")
    print(f"   GET  /health   - Health check")
    print(f"   GET  /schema   - Database schema")
    
    print(f"\n💡 Test:")
    print(f'   curl -X POST http://localhost:{port}/chat \\')
    print(f'     -H "Content-Type: application/json" \\')
    print(f'     -d \'{{"query": "highest sales in last 7 days"}}\'')
    
    print("\n💡 Press Ctrl+C to stop\n")
    
    try:
        app.run(host=config.server.host, port=port, debug=config.server.debug)
    except KeyboardInterrupt:
        print("\n👋 Shutting down...")


if __name__ == '__main__':
    main()