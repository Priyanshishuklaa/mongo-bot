"""
Schema Discovery Module
=======================

Automatically discovers and caches MongoDB database schema.

Features:
- Lists all collections
- Analyzes field names and types
- Caches results for performance

Usage:
    from core.schema_discovery import SchemaDiscovery
    
    schema = SchemaDiscovery(mongo_client, "my_database")
    schema_text = schema.discover_full_schema()
"""

from typing import Any, Dict, List
from datetime import datetime

from pymongo import MongoClient
from bson import ObjectId

from utils.logger import get_logger

logger = get_logger(__name__)


class SchemaDiscovery:
    """
    Discovers and caches MongoDB database schema.
    
    Attributes:
        schema_cache: Dict of collection schemas
        collection_list: List of collection names
        full_schema_text: Human-readable schema description
    """
    
    def __init__(self, mongo_client: MongoClient, db_name: str, sample_count: int = 3):
        """
        Initialize schema discovery.
        
        Args:
            mongo_client: Connected MongoDB client
            db_name: Database name to analyze
            sample_count: Number of docs to sample per collection
        """
        self.client = mongo_client
        self.db_name = db_name
        self.sample_count = sample_count
        
        # Cache storage
        self.schema_cache: Dict[str, Dict] = {}
        self.full_schema_text: str = ""
        self.collection_list: List[str] = []
    
    def discover_full_schema(self) -> str:
        """
        Discover and cache the full database schema.
        
        Returns:
            str: Human-readable schema description
        """
        try:
            db = self.client[self.db_name]
            collections = db.list_collection_names()
            self.collection_list = collections
            
            schema_parts = [
                f"DATABASE: {self.db_name}",
                f"COLLECTIONS: {len(collections)}",
                "=" * 50
            ]
            
            for coll_name in sorted(collections):
                coll = db[coll_name]
                count = coll.estimated_document_count()
                samples = list(coll.find().limit(self.sample_count))
                
                if not samples:
                    continue
                
                field_info = self._analyze_fields(samples)
                
                schema_parts.append(f"\n📁 COLLECTION: {coll_name}")
                schema_parts.append(f"   Documents: ~{count:,}")
                schema_parts.append(f"   Fields:")
                
                for field, info in field_info.items():
                    # Skip nested array details for cleaner output
                    if not field.startswith('items['):
                        schema_parts.append(f"      - {field}: {info['type']}")
                
                self.schema_cache[coll_name] = {
                    'fields': field_info,
                    'count': count
                }
            
            self.full_schema_text = "\n".join(schema_parts)
            logger.info(f"📋 Schema discovered: {len(collections)} collections")
            return self.full_schema_text
            
        except Exception as e:
            logger.error(f"Schema discovery error: {e}")
            return f"Error: {e}"
    
    def _analyze_fields(self, samples: List[Dict]) -> Dict[str, Dict]:
        """Analyze field types from sample documents."""
        field_info = {}
        for doc in samples:
            self._analyze_doc(doc, field_info, "")
        return field_info
    
    def _analyze_doc(self, doc: Dict, field_info: Dict, prefix: str):
        """Recursively analyze document fields."""
        for key, value in doc.items():
            full_key = f"{prefix}.{key}" if prefix else key
            if full_key not in field_info:
                field_info[full_key] = {'type': self._get_type(value)}
    
    def _get_type(self, value: Any) -> str:
        """Get human-readable type name."""
        if value is None:
            return "null"
        if isinstance(value, ObjectId):
            return "ObjectId"
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, int):
            return "integer"
        if isinstance(value, float):
            return "number"
        if isinstance(value, str):
            return "string"
        if isinstance(value, datetime):
            return "datetime"
        if isinstance(value, list):
            return "array"
        if isinstance(value, dict):
            if '$date' in value:
                return "datetime"
            if '$oid' in value:
                return "ObjectId"
            return "object"
        return type(value).__name__
    
    def get_collection_fields(self, collection_name: str) -> List[str]:
        """
        Get list of fields for a collection.
        
        Args:
            collection_name: Name of collection
        
        Returns:
            List of field names
        """
        if collection_name in self.schema_cache:
            return list(self.schema_cache[collection_name]['fields'].keys())
        return []
    
    def get_collection_count(self, collection_name: str) -> int:
        """
        Get document count for a collection.
        
        Args:
            collection_name: Name of collection
        
        Returns:
            Estimated document count
        """
        if collection_name in self.schema_cache:
            return self.schema_cache[collection_name]['count']
        return 0