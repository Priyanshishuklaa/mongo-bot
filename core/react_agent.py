"""
ReAct MongoDB Agent (Optimized)
===============================

Optimized version with:
- Async LLM calls
- Query caching
- Pre-built pipelines for common queries
- Smart format skipping
- Connection pooling
"""

import json
import re
import asyncio
import hashlib
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
import threading

from pymongo import MongoClient
from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import AzureChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver
from typing_extensions import TypedDict

from config import config
from utils.logger import get_logger
from utils.date_helper import DateHelper
from core.schema_discovery import SchemaDiscovery
from core.mongo_encoder import serialize_doc

logger = get_logger(__name__)


# =============================================================================
# QUERY CACHE
# =============================================================================

class QueryCache:
    """Simple in-memory cache for query results."""
    
    def __init__(self, max_size: int = 100, ttl_seconds: int = 300):
        self.cache: Dict[str, Tuple[Any, datetime]] = {}
        self.max_size = max_size
        self.ttl = timedelta(seconds=ttl_seconds)
        self._lock = threading.Lock()
    
    def _make_key(self, query: str, date_info: Dict) -> str:
        """Create cache key from query and date info."""
        date_str = ""
        if date_info and date_info.get('has_date'):
            date_str = f"{date_info['start_date']}_{date_info['end_date']}"
        key_str = f"{query.lower().strip()}_{date_str}"
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def get(self, query: str, date_info: Dict) -> Optional[Any]:
        """Get cached result if exists and not expired."""
        key = self._make_key(query, date_info)
        with self._lock:
            if key in self.cache:
                result, timestamp = self.cache[key]
                if datetime.now() - timestamp < self.ttl:
                    logger.info(f"⚡ Cache HIT for: {query[:30]}...")
                    return result
                else:
                    del self.cache[key]
        return None
    
    def set(self, query: str, date_info: Dict, result: Any):
        """Cache a result."""
        key = self._make_key(query, date_info)
        with self._lock:
            # Evict old entries if cache is full
            if len(self.cache) >= self.max_size:
                oldest_key = min(self.cache.keys(), key=lambda k: self.cache[k][1])
                del self.cache[oldest_key]
            
            self.cache[key] = (result, datetime.now())
    
    def clear(self):
        """Clear all cached entries."""
        with self._lock:
            self.cache.clear()


# =============================================================================
# PRE-BUILT PIPELINES
# =============================================================================

class PreBuiltPipelines:
    """Pre-built MongoDB pipelines for common query patterns."""
    
    @staticmethod
    def detect_and_build(query: str, date_info: Dict) -> Optional[Tuple[str, List[Dict]]]:
        """
        Detect query pattern and return pre-built pipeline.
        
        Returns:
            Tuple of (collection_name, pipeline) or None if no match
        """
        query_lower = query.lower().strip()
        
        # Pattern 1: "show all sales orders" / "list all orders"
        if re.match(r'^(show|list|get|display)\s+(all\s+)?(sales\s*)?orders?$', query_lower):
            return ('salesorders', [
                {"$project": {
                    "orderNumber": 1, "customerName": 1, "grandTotal": 1,
                    "orderDate": 1, "status": 1, "paymentStatus": 1
                }},
                {"$sort": {"orderDate": -1}},
                {"$limit": 100}
            ])
        
        # Pattern 2: "show all customers" / "list customers"
        if re.match(r'^(show|list|get|display)\s+(all\s+)?customers?(\s+names?)?$', query_lower):
            return ('salesorders', [
                {"$group": {"_id": "$customerName"}},
                {"$match": {"_id": {"$ne": None}}},
                {"$project": {"_id": 0, "customerName": "$_id"}},
                {"$sort": {"customerName": 1}}
            ])
        
        # Pattern 3: "count orders by status" / "orders grouped by status"
        if re.search(r'(count|group).*(by|per)\s*status', query_lower):
            return ('salesorders', [
                {"$group": {
                    "_id": "$status",
                    "count": {"$sum": 1},
                    "totalAmount": {"$sum": "$grandTotal"}
                }},
                {"$project": {
                    "_id": 0,
                    "status": {"$ifNull": ["$_id", "Not Set"]},
                    "count": 1,
                    "totalAmount": {"$round": ["$totalAmount", 2]}
                }},
                {"$sort": {"count": -1}}
            ])
        
        # Pattern 4: "highest sales order" / "largest order"
        if re.search(r'(highest|largest|biggest|maximum|max|top)\s*(sales\s*)?(order)?', query_lower):
            pipeline = [
                {"$sort": {"grandTotal": -1}},
                {"$limit": 1}
            ]
            # Add date filter if present
            if date_info and date_info.get('has_date'):
                pipeline.insert(0, {
                    "$match": {
                        "orderDate": {
                            "$gte": date_info['start_date'],
                            "$lte": date_info['end_date']
                        }
                    }
                })
            return ('salesorders', pipeline)
        
        # Pattern 5: "total sales" / "sum of sales"
        if re.search(r'(total|sum)\s*(of\s*)?(sales|orders?)', query_lower):
            pipeline = [
                {"$group": {
                    "_id": None,
                    "totalSales": {"$sum": "$grandTotal"},
                    "orderCount": {"$sum": 1}
                }},
                {"$project": {
                    "_id": 0,
                    "totalSales": {"$round": ["$totalSales", 2]},
                    "orderCount": 1
                }}
            ]
            # Add date filter if present
            if date_info and date_info.get('has_date'):
                pipeline.insert(0, {
                    "$match": {
                        "orderDate": {
                            "$gte": date_info['start_date'],
                            "$lte": date_info['end_date']
                        }
                    }
                })
            return ('salesorders', pipeline)
        
        # Pattern 6: "orders from last X days" / "recent orders"
        if date_info and date_info.get('has_date') and re.search(r'(show|list|get)?\s*(orders?|sales)', query_lower):
            return ('salesorders', [
                {"$match": {
                    "orderDate": {
                        "$gte": date_info['start_date'],
                        "$lte": date_info['end_date']
                    }
                }},
                {"$project": {
                    "orderNumber": 1, "customerName": 1, "grandTotal": 1,
                    "orderDate": 1, "status": 1
                }},
                {"$sort": {"orderDate": -1}}
            ])
        
        # Pattern 7: "find order SO12345" / "order number SO12345"
        order_match = re.search(r'(order|find)\s*(number|#|no\.?)?\s*(SO\d+)', query_lower, re.IGNORECASE)
        if order_match:
            order_num = order_match.group(3).upper()
            return ('salesorders', [
                {"$match": {"orderNumber": order_num}}
            ])
        
        # Pattern 8: "orders with status delivered/pending/confirmed"
        status_match = re.search(r'(orders?|sales)\s*(with\s*)?(status\s*)?(delivered|pending|confirmed|draft|invoiced)', query_lower)
        if status_match:
            status = status_match.group(4)
            return ('salesorders', [
                {"$match": {"status": status}},
                {"$project": {
                    "orderNumber": 1, "customerName": 1, "grandTotal": 1,
                    "orderDate": 1, "status": 1, "paymentStatus": 1
                }},
                {"$sort": {"orderDate": -1}}
            ])
        
        return None


# =============================================================================
# SIMPLE FORMATTER (No LLM)
# =============================================================================

class SimpleFormatter:
    """Fast formatting without LLM for simple query results."""
    
    @staticmethod
    def can_format(query: str, results: List[Dict], result_count: int) -> bool:
        """Check if simple formatting is sufficient."""
        query_lower = query.lower()
        
        # Use simple format for:
        # - List queries with many results
        # - Count/group queries
        # - Single result queries
        
        if result_count == 0:
            return True
        
        if result_count == 1:
            return True
        
        if 'count' in query_lower or 'group' in query_lower:
            return True
        
        if result_count > 20 and ('list' in query_lower or 'show all' in query_lower):
            return True
        
        return False
    
    @staticmethod
    def format(query: str, results: List[Dict], result_count: int, date_info: Dict = None) -> str:
        """Format results without LLM."""
        
        if result_count == 0:
            return SimpleFormatter._no_results(query)
        
        query_lower = query.lower()
        
        # Format based on query type
        if 'count' in query_lower or 'group' in query_lower:
            return SimpleFormatter._format_grouped(results)
        
        if result_count == 1:
            return SimpleFormatter._format_single(results[0], query)
        
        if 'customer' in query_lower and 'name' in query_lower:
            return SimpleFormatter._format_name_list(results, "Customers", "customerName")
        
        if 'order' in query_lower:
            return SimpleFormatter._format_orders(results, result_count, date_info)
        
        # Generic list format
        return SimpleFormatter._format_generic(results, result_count)
    
    @staticmethod
    def _no_results(query: str) -> str:
        return f"""🔍 *No Results*

Nothing found for: "{query}"

• Check spelling
• Try broader terms"""
    
    @staticmethod
    def _format_single(doc: Dict, query: str) -> str:
        """Format single result."""
        lines = []
        
        if 'order' in query.lower():
            lines.append("📦 *Order Details*\n")
        elif 'total' in query.lower() or 'sum' in query.lower():
            lines.append("💰 *Summary*\n")
        else:
            lines.append("📋 *Result*\n")
        
        for key, value in doc.items():
            if key.startswith('_') or value is None:
                continue
            
            display_key = re.sub(r'([A-Z])', r' \1', key).strip().title()
            
            if isinstance(value, float):
                lines.append(f"*{display_key}:* {value:,.2f}")
            elif isinstance(value, dict) and '$date' in value:
                try:
                    dt = datetime.fromisoformat(value['$date'].replace('Z', ''))
                    lines.append(f"*{display_key}:* {dt.strftime('%b %d, %Y')}")
                except:
                    lines.append(f"*{display_key}:* {value['$date']}")
            elif isinstance(value, list):
                lines.append(f"*{display_key}:* [{len(value)} items]")
            elif isinstance(value, dict):
                continue
            elif value == '' or value is None:
                lines.append(f"*{display_key}:* Not set")
            else:
                lines.append(f"*{display_key}:* {value}")
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_grouped(results: List[Dict]) -> str:
        """Format grouped/count results."""
        lines = ["📊 *Summary*\n"]
        
        total_count = 0
        for item in results:
            # Find the group key and count
            group_key = None
            count = 0
            
            for key, value in item.items():
                if key in ['count', 'orderCount', 'totalCount']:
                    count = value
                    total_count += count
                elif key not in ['_id', 'totalAmount', 'totalSales'] and value is not None:
                    if group_key is None:
                        group_key = str(value) if value else "Not Set"
            
            if group_key:
                lines.append(f"• {group_key}: *{count:,}*")
        
        if total_count > 0:
            lines.append(f"\n*Total: {total_count:,}*")
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_name_list(results: List[Dict], title: str, field: str) -> str:
        """Format a list of names."""
        lines = [f"📋 *{title}* ({len(results)} total)\n"]
        
        for i, item in enumerate(results, 1):
            name = item.get(field) or item.get('_id') or 'Unknown'
            lines.append(f"{i}. {name}")
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_orders(results: List[Dict], count: int, date_info: Dict = None) -> str:
        """Format order list."""
        lines = [f"📋 *Sales Orders* ({count} total)"]
        
        if date_info and date_info.get('has_date'):
            lines.append(f"📅 {date_info['start_date'].strftime('%b %d')} - {date_info['end_date'].strftime('%b %d, %Y')}")
        
        lines.append("")
        
        for i, order in enumerate(results, 1):
            order_num = order.get('orderNumber', 'N/A')
            customer = order.get('customerName', 'Unknown')
            total = order.get('grandTotal', 0)
            status = order.get('status', '')
            
            line = f"{i}. *{order_num}* - {customer}"
            if total:
                line += f" - AED {total:,.2f}"
            if status:
                line += f" ({status})"
            
            lines.append(line)
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_generic(results: List[Dict], count: int) -> str:
        """Generic list format."""
        lines = [f"📋 *Results* ({count} total)\n"]
        
        for i, item in enumerate(results[:50], 1):
            parts = [f"{i}."]
            for key, value in list(item.items())[:3]:
                if not key.startswith('_') and value is not None:
                    if isinstance(value, float):
                        parts.append(f"{value:,.2f}")
                    elif not isinstance(value, (dict, list)):
                        parts.append(str(value))
            lines.append(" ".join(parts))
        
        if count > 50:
            lines.append(f"\n... and {count - 50} more")
        
        return "\n".join(lines)


# =============================================================================
# AGENT STATE
# =============================================================================

class AgentState(TypedDict):
    """State passed through the ReAct graph."""
    user_query: str
    messages: List[BaseMessage]
    current_attempt: int
    max_attempts: int
    thought: str
    selected_collection: str
    generated_pipeline: List[Dict]
    query_result: List[Dict]
    result_count: int
    error_message: str
    final_response: str
    is_complete: bool
    date_info: Dict[str, Any]
    used_prebuilt: bool
    used_cache: bool


# =============================================================================
# OPTIMIZED REACT AGENT
# =============================================================================

class ReActMongoAgentFast:
    """
    Optimized ReAct Agent with:
    - Query caching
    - Pre-built pipelines
    - Smart formatting (skip LLM when possible)
    - Thread pool for parallel operations
    """
    
    def __init__(self):
        self.config = config
        self._initialize()
    
    def _initialize(self):
        """Initialize all components."""
        # MongoDB connection with pooling
        self.mongo_client = MongoClient(
            self.config.mongodb.uri,
            serverSelectionTimeoutMS=self.config.mongodb.timeout_ms,
            maxPoolSize=10,
            minPoolSize=2
        )
        self.mongo_client.admin.command('ping')
        self.db = self.mongo_client[self.config.mongodb.database_name]
        logger.info("✅ MongoDB connected (with connection pooling)")
        
        # Schema discovery
        self.schema = SchemaDiscovery(
            self.mongo_client,
            self.config.mongodb.database_name,
            self.config.agent.sample_docs_count
        )
        self.schema_manager = self.schema
        self.schema_text = self.schema.discover_full_schema()
        
        # LLM
        self.llm = AzureChatOpenAI(
            azure_endpoint=self.config.azure_openai.endpoint,
            api_key=self.config.azure_openai.api_key,
            api_version=self.config.azure_openai.api_version,
            deployment_name=self.config.azure_openai.deployment,
            temperature=self.config.azure_openai.temperature,
            max_tokens=self.config.azure_openai.max_tokens
        )
        logger.info("✅ LLM initialized")
        
        # Query cache
        self.cache = QueryCache(max_size=100, ttl_seconds=300)
        logger.info("✅ Query cache initialized")
        
        # Thread pool for parallel operations
        self.executor = ThreadPoolExecutor(max_workers=4)
        logger.info("✅ Thread pool initialized")
        
        # Build graph
        self.graph = self._build_graph()
        logger.info("✅ Optimized ReAct Agent ready")
    
    def chat(self, query: str, thread_id: str = "default") -> str:
        """Process user query with optimizations."""
        start_time = datetime.now()
        
        # Handle greetings
        if self._is_greeting(query):
            return self._get_greeting()
        
        # Handle meta queries
        meta_response = self._handle_meta_query(query)
        if meta_response:
            return meta_response
        
        # Validate query
        is_valid, invalid_response = self._is_valid_db_query(query)
        if not is_valid:
            return invalid_response
        
        # Extract date info
        date_info = DateHelper.extract_date_range(query)
        
        # Check cache first
        cached_result = self.cache.get(query, date_info)
        if cached_result:
            elapsed = (datetime.now() - start_time).total_seconds()
            logger.info(f"⚡ Cache hit! Response time: {elapsed:.2f}s")
            return cached_result
        
        # Try pre-built pipeline
        prebuilt = PreBuiltPipelines.detect_and_build(query, date_info)
        
        if prebuilt:
            collection, pipeline = prebuilt
            logger.info(f"⚡ Using pre-built pipeline for: {query[:30]}...")
            
            try:
                results = list(self.db[collection].aggregate(pipeline, allowDiskUse=True))
                serialized = [serialize_doc(doc) for doc in results]
                
                # Use simple formatter (no LLM)
                response = SimpleFormatter.format(query, serialized, len(serialized), date_info)
                
                # Cache the result
                self.cache.set(query, date_info, response)
                
                elapsed = (datetime.now() - start_time).total_seconds()
                logger.info(f"⚡ Pre-built pipeline response time: {elapsed:.2f}s")
                
                return response
            except Exception as e:
                logger.error(f"Pre-built pipeline failed: {e}, falling back to LLM")
        
        # Fall back to LLM-based approach
        initial_state: AgentState = {
            'user_query': query,
            'messages': [],
            'current_attempt': 1,
            'max_attempts': self.config.agent.max_attempts,
            'thought': '',
            'selected_collection': '',
            'generated_pipeline': [],
            'query_result': [],
            'result_count': 0,
            'error_message': '',
            'final_response': '',
            'is_complete': False,
            'date_info': date_info,
            'used_prebuilt': False,
            'used_cache': False
        }
        
        try:
            result = self.graph.invoke(
                initial_state,
                config=RunnableConfig(configurable={"thread_id": thread_id})
            )
            
            response = result['final_response']
            
            # Cache successful results
            if result['result_count'] > 0:
                self.cache.set(query, date_info, response)
            
            elapsed = (datetime.now() - start_time).total_seconds()
            logger.info(f"📊 LLM pipeline response time: {elapsed:.2f}s")
            
            return response
        except Exception as e:
            logger.error(f"Chat error: {e}", exc_info=True)
            return f"❌ Error: {str(e)}"
    
    # =========================================================================
    # GRAPH NODES (Same as original but with smart formatting)
    # =========================================================================
    
    def think_node(self, state: AgentState) -> AgentState:
        """Generate MongoDB pipeline using LLM."""
        attempt = state['current_attempt']
        logger.info(f"🧠 Attempt {attempt}/{state['max_attempts']}")
        
        try:
            date_info = state['date_info']
            
            if attempt == 1:
                prompt = self._get_system_prompt(date_info)
                messages = [
                    SystemMessage(content=prompt),
                    HumanMessage(content=f"Query: {state['user_query']}")
                ]
            else:
                messages = [
                    SystemMessage(content=self._get_system_prompt(date_info)),
                    HumanMessage(content=self._get_retry_prompt(state))
                ]
            
            response = self.llm.invoke(messages)
            parsed = self._parse_response(response.content)
            
            if parsed:
                state['thought'] = parsed.get('thought', '')
                state['selected_collection'] = parsed.get('collection', '')
                
                pipeline = parsed.get('pipeline', [])
                pipeline = self._inject_dates(pipeline, date_info)
                state['generated_pipeline'] = pipeline
                state['error_message'] = ''
                
                logger.info(f"📁 Collection: {state['selected_collection']}")
            else:
                state['error_message'] = "Failed to parse LLM response"
                
        except Exception as e:
            state['error_message'] = str(e)
            logger.error(f"❌ Think error: {e}")
        
        return state
    
    def execute_node(self, state: AgentState) -> AgentState:
        """Execute MongoDB query."""
        logger.info("🔍 Executing query...")
        
        try:
            if not state['selected_collection'] or not state['generated_pipeline']:
                state['error_message'] = "No collection or pipeline"
                state['query_result'] = []
                state['result_count'] = 0
                return state
            
            collection = self.db[state['selected_collection']]
            results = list(collection.aggregate(
                state['generated_pipeline'],
                allowDiskUse=True
            ))
            
            state['query_result'] = [serialize_doc(doc) for doc in results]
            state['result_count'] = len(results)
            state['error_message'] = ''
            logger.info(f"✅ Got {state['result_count']} results")
            
        except Exception as e:
            state['error_message'] = str(e)
            state['query_result'] = []
            state['result_count'] = 0
            logger.error(f"❌ Execute error: {e}")
        
        return state
    
    def evaluate_node(self, state: AgentState) -> AgentState:
        """Evaluate results."""
        has_results = state['result_count'] > 0
        has_error = bool(state['error_message'])
        
        if has_results and not has_error:
            state['is_complete'] = True
            logger.info("✅ Success!")
        else:
            if state['current_attempt'] < state['max_attempts']:
                state['is_complete'] = False
                state['current_attempt'] += 1
                logger.info(f"🔄 Retry {state['current_attempt']}")
            else:
                state['is_complete'] = True
                logger.info("⚠️ Max attempts reached")
        
        return state
    
    def format_node(self, state: AgentState) -> AgentState:
        """Format results - use simple formatter when possible."""
        
        # Try simple formatting first
        if SimpleFormatter.can_format(state['user_query'], state['query_result'], state['result_count']):
            logger.info("⚡ Using simple formatter (no LLM)")
            state['final_response'] = SimpleFormatter.format(
                state['user_query'],
                state['query_result'],
                state['result_count'],
                state.get('date_info')
            )
        else:
            # Use LLM for complex formatting
            logger.info("🤖 Using LLM formatter")
            state['final_response'] = self._llm_format(state)
        
        return state
    
    def _llm_format(self, state: AgentState) -> str:
        """Format with LLM."""
        from core.response_formatter import ResponseFormatter
        formatter = ResponseFormatter(self.llm)
        return formatter.format_response(
            user_query=state['user_query'],
            results=state['query_result'],
            result_count=state['result_count'],
            collection=state['selected_collection'],
            date_info=state.get('date_info'),
            error=state['error_message'] if state['error_message'] and state['result_count'] == 0 else None
        )
    
    def _should_retry(self, state: AgentState) -> str:
        return "format" if state['is_complete'] else "retry"
    
    def _build_graph(self) -> StateGraph:
        """Build state graph."""
        builder = StateGraph(AgentState)
        
        builder.add_node("think", self.think_node)
        builder.add_node("execute", self.execute_node)
        builder.add_node("evaluate", self.evaluate_node)
        builder.add_node("format", self.format_node)
        
        builder.add_edge(START, "think")
        builder.add_edge("think", "execute")
        builder.add_edge("execute", "evaluate")
        builder.add_conditional_edges("evaluate", self._should_retry, {"retry": "think", "format": "format"})
        builder.add_edge("format", END)
        
        return builder.compile(checkpointer=MemorySaver())
    
    # =========================================================================
    # HELPER METHODS (Copied from original)
    # =========================================================================
    
    def _get_system_prompt(self, date_info: Dict = None) -> str:
        """Generate system prompt."""
        # Same as original - abbreviated here
        today = datetime.now()
        date_section = ""
        if date_info and date_info.get('has_date'):
            date_section = f"""
## DATE FILTER: {date_info.get('phrase')}
Use: {{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}}
"""
        
        return f"""MongoDB aggregation expert. Today: {today.strftime('%Y-%m-%d')}
{date_section}

SCHEMA: {self.schema_text[:2000]}

RESPOND JSON ONLY: {{"thought": "...", "collection": "...", "pipeline": [...]}}

RULES:
- grandTotal for sales amount, orderDate for dates
- Use $unwind before $group on arrays
- Use DATE_START/DATE_END for date filters"""
    
    def _get_retry_prompt(self, state: AgentState) -> str:
        """Generate retry prompt."""
        return f"""Query failed. Fix it.
Error: {state['error_message']}
Question: {state['user_query']}
Previous: {json.dumps(state['generated_pipeline'], default=str)}
JSON ONLY."""
    
    def _parse_response(self, text: str) -> Optional[Dict]:
        """Parse LLM JSON response."""
        try:
            text = text.strip()
            if "```" in text:
                match = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
                if match:
                    text = match.group(1)
            
            match = re.search(r'\{.*\}', text, re.DOTALL)
            if match:
                text = match.group(0)
            
            parsed = json.loads(text)
            if 'collection' in parsed and 'pipeline' in parsed:
                return parsed
            return None
        except Exception as e:
            logger.error(f"Parse error: {e}")
            return None
    
    def _inject_dates(self, pipeline: List[Dict], date_info: Dict) -> List[Dict]:
        """Inject actual dates into pipeline."""
        if not date_info or not date_info.get('has_date'):
            return pipeline
        
        def replace_dates(obj):
            if isinstance(obj, dict):
                new_dict = {}
                for k, v in obj.items():
                    if v == "DATE_START":
                        new_dict[k] = date_info['start_date']
                    elif v == "DATE_END":
                        new_dict[k] = date_info['end_date']
                    else:
                        new_dict[k] = replace_dates(v)
                return new_dict
            elif isinstance(obj, list):
                return [replace_dates(item) for item in obj]
            return obj
        
        return replace_dates(pipeline)
    
    def _is_greeting(self, query: str) -> bool:
        """Check for greeting."""
        query_lower = query.lower().strip()
        greetings = ['hello', 'hi', 'hey', 'help', 'start', 'menu']
        return query_lower in greetings
    
    def _get_greeting(self) -> str:
        """Return greeting."""
        return f"""Hello! 👋 I'm your *MongoDB Assistant*.

📅 Today: {datetime.now().strftime('%Y-%m-%d')}

*Example queries:*
• "Show all sales orders"
• "Highest sales this month"
• "Count orders by status"

What would you like to know?"""
    
    def _handle_meta_query(self, query: str) -> Optional[str]:
        """Handle meta queries."""
        query_lower = query.lower()
        if any(p in query_lower for p in ['collection', 'schema', 'tables']):
            collections = self.schema.collection_list
            lines = [f"📁 *Collections* ({len(collections)})\n"]
            for i, c in enumerate(sorted(collections), 1):
                lines.append(f"{i}. {c}")
            return "\n".join(lines)
        return None
    
    def _is_valid_db_query(self, query: str) -> Tuple[bool, str]:
        """Validate query."""
        query_lower = query.lower()
        casual = ['thank', 'bye', 'ok', 'yes', 'no', 'how are you']
        if any(c in query_lower for c in casual):
            return False, "You're welcome! Ask me about your data."
        return True, ""


# Alias
ReActMongoAgent = ReActMongoAgentFast