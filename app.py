"""
MongoDB ReAct Chatbot - Main Application
========================================

This is the main entry point for the WhatsApp MongoDB ReAct Chatbot.

Features:
- WhatsApp webhook for receiving/responding to messages
- REST API for testing and management
- Health check endpoints for monitoring

Usage:
    # Development
    python app.py
    
    # Production with gunicorn
    gunicorn app:app --bind 0.0.0.0:5000 --workers 2

Project Structure:
    whatsapp_chatbot/
    ├── app.py                  # This file - entry point
    ├── config.py               # Configuration management
    ├── routes.py               # Flask routes
    ├── chat_engine.py          # MongoDB ReAct chatbot
    ├── services/               # Business logic services
    │   ├── whatsapp_service.py
    │   ├── session_manager.py
    │   └── chatbot_service.py
    └── utils/                  # Utilities
        ├── logger.py
        └── message_formatter.py
"""

import sys
from flask import Flask
from flask_cors import CORS

from config import config
from routes import register_routes
from services.chatbot_service import get_chatbot, ChatbotError
from utils.logger import setup_logging, get_logger


# =============================================================================
# APPLICATION FACTORY
# =============================================================================

def create_app() -> Flask:
    """
    Create and configure the Flask application.
    
    This factory pattern allows for easier testing and configuration.
    
    Returns:
        Flask: Configured Flask application
    """
    # Setup logging first
    setup_logging()
    logger = get_logger(__name__)
    
    # Create Flask app
    app = Flask(__name__)
    app.secret_key = config.server.secret_key
    
    # Enable CORS for API access
    CORS(app)
    
    # Register routes
    register_routes(app)
    
    logger.info("✅ Flask application created")
    return app


# =============================================================================
# STARTUP HELPERS
# =============================================================================

def print_banner() -> None:
    """Print startup banner."""
    print("\n" + "=" * 70)
    print("🤖 WHATSAPP MONGODB REACT CHATBOT")
    print("   Natural language to MongoDB queries with self-correction")
    print("=" * 70)


def print_config_summary() -> None:
    """Print configuration summary."""
    print("\n📋 Configuration:")
    print(f"   Database:     {config.mongodb.database_name}")
    print(f"   Max Attempts: {config.agent.max_attempts}")
    print(f"   Server Port:  {config.server.port}")
    
    # WhatsApp status
    missing = config.validate_whatsapp()
    if missing:
        print(f"\n⚠️  WhatsApp not configured (missing: {', '.join(missing)})")
        print("   Use /chat endpoint for testing without WhatsApp.")
    else:
        print("\n✅ WhatsApp integration configured")


def print_endpoints(port: int) -> None:
    """Print available endpoints."""
    print("\n📍 Endpoints:")
    print(f"   POST http://localhost:{port}/webhook  - WhatsApp webhook")
    print(f"   POST http://localhost:{port}/chat     - Test chatbot")
    print(f"   GET  http://localhost:{port}/health   - Health check")
    print(f"   GET  http://localhost:{port}/stats    - Statistics")
    print(f"   GET  http://localhost:{port}/schema   - Database schema")


def print_test_command(port: int) -> None:
    """Print test curl command."""
    print("\n💡 Test locally:")
    print(f'   curl -X POST http://localhost:{port}/chat \\')
    print(f'     -H "Content-Type: application/json" \\')
    print(f'     -d \'{{"query": "show all customers"}}\'')


def validate_config() -> bool:
    """
    Validate required configuration.
    
    Returns:
        bool: True if valid, False if errors
    """
    errors = config.validate()
    if errors:
        print("\n❌ Configuration Errors:")
        for error in errors:
            print(f"   • {error}")
        print("\n💡 Create a .env file with required variables.")
        return False
    return True


def initialize_chatbot() -> bool:
    """
    Initialize chatbot on startup.
    
    Returns:
        bool: True if successful
    """
    try:
        print("\n📦 Initializing chatbot...")
        bot = get_chatbot()
        print(f"✅ Chatbot ready!")
        print(f"   Database:    {config.mongodb.database_name}")
        print(f"   Collections: {len(bot.schema_manager.collection_list)}")
        return True
    except ChatbotError as e:
        print(f"\n❌ Chatbot initialization failed: {e}")
        return False


# =============================================================================
# CREATE APP INSTANCE
# =============================================================================

# Create the Flask app (used by gunicorn and direct run)
app = create_app()


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def main() -> None:
    """
    Main entry point for the application.
    
    Validates config, initializes chatbot, and starts server.
    """
    logger = get_logger(__name__)
    
    print_banner()
    
    # Validate configuration
    if not validate_config():
        sys.exit(1)
    
    print_config_summary()
    
    # Initialize chatbot
    if not initialize_chatbot():
        print("\n💡 Check your MongoDB and Azure OpenAI credentials in .env")
        sys.exit(1)
    
    # Start server
    print("\n" + "=" * 70)
    print("🌐 Starting Server")
    print("=" * 70)
    
    port = config.server.port
    print(f"\n✨ Running on http://localhost:{port}")
    
    print_endpoints(port)
    print_test_command(port)
    
    print("\n💡 Press Ctrl+C to stop\n")
    
    try:
        app.run(
            host=config.server.host,
            port=config.server.port,
            debug=config.server.debug
        )
    except KeyboardInterrupt:
        print("\n\n👋 Shutting down...")
        logger.info("Server stopped by user")


if __name__ == '__main__':
    main()