"""
Message Formatter Module
========================

Utilities for formatting messages for WhatsApp.

Usage:
    from utils.message_formatter import format_for_whatsapp
    
    formatted = format_for_whatsapp(raw_response)
"""

WHATSAPP_MAX_LENGTH = 4096
SAFE_MAX_LENGTH = 4000


def format_for_whatsapp(
    message: str,
    max_length: int = SAFE_MAX_LENGTH,
    add_footer: bool = True
) -> str:
    """Format a message for WhatsApp delivery."""
    if not message:
        return "⚠️ Sorry, no data found for your request."
    
    # Convert markdown bold to WhatsApp bold
    message = message.replace("**", "*")
    
    # Remove code block markers
    message = message.replace("```", "")
    
    # Clean up multiple spaces
    while "  " in message:
        message = message.replace("  ", " ")
    
    # Clean up separator lines
    message = message.replace("━━━", "───")
    message = message.replace("===", "───")
    
    # Truncate if too long
    if len(message) > max_length:
        truncate_at = max_length - 100
        last_newline = message.rfind('\n', 0, truncate_at)
        if last_newline > truncate_at - 200:
            truncate_at = last_newline
        
        message = (
            message[:truncate_at]
            + "\n\n⚠️ *Message shortened*\n"
            "Please ask for fewer records or apply filters."
        )
    
    # Add friendly footer
    if add_footer and not message.rstrip().endswith("?"):
        message += "\n\n👉 Feel free to ask more questions!"
    
    return message


def format_error_message(error: str) -> str:
    """Format an error message for user display."""
    return (
        f"❌ *Error:* {error}\n\n"
        "Please try again or rephrase your question."
    )


def format_success_message(message: str) -> str:
    """Format a success/confirmation message."""
    return f"✅ {message}"


def format_schema_message(schema_text: str, max_length: int = 3900) -> str:
    """Format database schema for WhatsApp display."""
    if len(schema_text) > max_length:
        schema_text = schema_text[:max_length - 50] + "\n\n... (truncated)"
    return f"📋 *Database Schema:*\n\n{schema_text}"


def format_help_message() -> str:
    """Generate a help message with available commands."""
    return """🤖 *MongoDB Chatbot Help*

*Available Commands:*
• *clear* / *reset* - Clear your session
• *schema* - View database structure
• *help* - Show this message

*Example Queries:*
• "Show all customers"
• "Highest sales in last 7 days"
• "Orders from this month"
• "Find invoice INV25120001"

Just type your question in plain English!"""