"""
Message Formatter Module
========================

This module provides utilities for formatting messages for WhatsApp.

Features:
- Convert markdown to WhatsApp format
- Handle message length limits (WhatsApp max: 4096 chars)
- Clean up special characters
- Format error and help messages

Usage:
    from utils.message_formatter import format_for_whatsapp, format_error_message
    
    formatted = format_for_whatsapp(raw_response)
    error_msg = format_error_message("Something went wrong")
"""

# =============================================================================
# CONSTANTS
# =============================================================================

# WhatsApp has a 4096 character limit, we use 4000 for safety buffer
WHATSAPP_MAX_LENGTH = 4096
SAFE_MAX_LENGTH = 4000


# =============================================================================
# MAIN FORMATTING FUNCTIONS
# =============================================================================

def format_for_whatsapp(
    message: str,
    max_length: int = SAFE_MAX_LENGTH,
    add_footer: bool = True
) -> str:
    """
    Format a message for WhatsApp delivery.
    
    Performs these transformations:
    1. Convert markdown bold (**text**) to WhatsApp bold (*text*)
    2. Remove code block markers (```)
    3. Clean up multiple spaces
    4. Replace special separator characters
    5. Truncate long messages with warning
    6. Add friendly footer (optional)
    
    Args:
        message: Raw message text to format
        max_length: Maximum allowed length (default: 4000)
        add_footer: Whether to add "Feel free to ask" footer
    
    Returns:
        str: Formatted message ready for WhatsApp
    
    Example:
        >>> raw = "**Hello** World!"
        >>> print(format_for_whatsapp(raw))
        '*Hello* World!
        
        👉 Feel free to ask more questions!'
    """
    # Handle empty/None messages
    if not message:
        return "⚠️ Sorry, no data found for your request."
    
    # Step 1: Convert markdown bold to WhatsApp bold
    message = message.replace("**", "*")
    
    # Step 2: Remove code block markers
    message = message.replace("```", "")
    
    # Step 3: Clean up multiple spaces
    while "  " in message:
        message = message.replace("  ", " ")
    
    # Step 4: Clean up separator lines
    message = message.replace("━━━", "───")
    message = message.replace("===", "───")
    
    # Step 5: Truncate if too long
    if len(message) > max_length:
        truncate_at = max_length - 100
        
        # Try to break at a newline for cleaner truncation
        last_newline = message.rfind('\n', 0, truncate_at)
        if last_newline > truncate_at - 200:
            truncate_at = last_newline
        
        message = (
            message[:truncate_at]
            + "\n\n⚠️ *Message shortened*\n"
            "Please ask for fewer records or apply filters."
        )
    
    # Step 6: Add friendly footer
    if add_footer and not message.rstrip().endswith("?"):
        message += "\n\n👉 Feel free to ask more questions!"
    
    return message


def format_error_message(error: str) -> str:
    """
    Format an error message for user display.
    
    Args:
        error: Error description
    
    Returns:
        str: Formatted error message
    
    Example:
        >>> print(format_error_message("Connection failed"))
        '❌ *Error:* Connection failed
        
        Please try again or rephrase your question.'
    """
    return (
        f"❌ *Error:* {error}\n\n"
        "Please try again or rephrase your question."
    )


def format_success_message(message: str) -> str:
    """
    Format a success/confirmation message.
    
    Args:
        message: Success message text
    
    Returns:
        str: Formatted success message
    
    Example:
        >>> print(format_success_message("Session cleared"))
        '✅ Session cleared'
    """
    return f"✅ {message}"


def format_schema_message(schema_text: str, max_length: int = 3900) -> str:
    """
    Format database schema for WhatsApp display.
    
    Args:
        schema_text: Raw schema text from chatbot
        max_length: Maximum length (default: 3900 to leave room for header)
    
    Returns:
        str: Formatted schema message with header
    """
    # Truncate if necessary
    if len(schema_text) > max_length:
        schema_text = schema_text[:max_length - 50] + "\n\n... (truncated)"
    
    return f"📋 *Database Schema:*\n\n{schema_text}"


def format_help_message() -> str:
    """
    Generate a help message with available commands and examples.
    
    Returns:
        str: Formatted help message
    """
    return """🤖 *MongoDB Chatbot Help*

*Available Commands:*
• *clear* / *reset* - Clear your session and start fresh
• *schema* - View database structure
• *help* - Show this help message

*Example Queries:*
• "Show all customers"
• "Find invoice INV25120001"
• "List orders with status pending"
• "Total sales grouped by category"
• "Show product details for items in order SO25110001"

Just type your question in plain English!"""