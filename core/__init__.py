"""
Core Package
============

Core components for the MongoDB ReAct Chatbot.

Modules:
    - react_agent: Main ReAct agent with state machine
    - schema_discovery: Database schema discovery
    - mongo_encoder: JSON encoding for MongoDB types
    - response_formatter: LLM-powered response formatting

Usage:
    from core import ReActMongoAgent
    
    agent = ReActMongoAgent()
    response = agent.chat("Show all orders")
"""

from core.react_agent import ReActMongoAgent, AgentState
from core.schema_discovery import SchemaDiscovery
from core.mongo_encoder import MongoJSONEncoder, serialize_doc
from core.response_formatter import ResponseFormatter

__all__ = [
    'ReActMongoAgent',
    'AgentState',
    'SchemaDiscovery',
    'MongoJSONEncoder',
    'serialize_doc',
    'ResponseFormatter'
]