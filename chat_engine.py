"""
Chat Engine Module
==================

Simple wrapper that exports the MongoDB chatbot.

This file maintains backward compatibility - just import from here
and use the same interface as before.

Usage:
    from chat_engine import MongoDBChatbot
    
    bot = MongoDBChatbot()
    response = bot.chat("Show all orders")
"""

from core.react_agent import ReActMongoAgent

# Alias for backward compatibility
MongoDBChatbot = ReActMongoAgent

__all__ = ['MongoDBChatbot', 'ReActMongoAgent']


# =============================================================================
# CLI MAIN (for testing)
# =============================================================================

if __name__ == "__main__":
    import uuid
    
    print("\n🤖 MongoDB ReAct Chatbot\n")
    
    try:
        agent = ReActMongoAgent()
        print("✅ Ready! Type 'exit' to quit, 'schema' to see structure.\n")
        
        while True:
            user_input = input("You: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() == 'exit':
                print("👋 Goodbye!")
                break
            
            if user_input.lower() == 'schema':
                print(f"\n{agent.schema_text}\n")
                continue
            
            response = agent.chat(
                user_input,
                thread_id=f"cli_{uuid.uuid4().hex[:8]}"
            )
            print(f"\nAssistant: {response}\n")
            
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!")
    except Exception as e:
        print(f"\n❌ Error: {e}")