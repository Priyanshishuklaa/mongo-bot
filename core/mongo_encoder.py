"""
MongoDB JSON Encoder Module
===========================

Handles serialization of MongoDB-specific types like ObjectId and datetime.

Usage:
    from core.mongo_encoder import MongoJSONEncoder, serialize_doc
    
    json_str = json.dumps(doc, cls=MongoJSONEncoder)
    safe_doc = serialize_doc(doc)
"""

import json
from datetime import datetime
from typing import Dict, Any

from bson import ObjectId


class MongoJSONEncoder(json.JSONEncoder):
    """
    JSON encoder that handles MongoDB-specific types.
    
    Converts:
        - ObjectId -> string
        - datetime -> ISO format string
    """
    
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


def serialize_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert MongoDB document to JSON-safe dictionary.
    
    Args:
        doc: MongoDB document with potential ObjectId/datetime fields
    
    Returns:
        Dict with all values JSON-serializable
    
    Example:
        >>> doc = {'_id': ObjectId('...'), 'date': datetime.now()}
        >>> safe = serialize_doc(doc)
        >>> json.dumps(safe)  # Works!
    """
    return json.loads(json.dumps(doc, cls=MongoJSONEncoder))