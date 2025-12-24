"""
MongoDB ReAct Chatbot Engine (Fixed Date Handling)
==================================================

Converts natural language to MongoDB queries with self-correction.
Now with proper date handling for time-based queries.
"""

import json
import re
import uuid
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta

# MongoDB
from pymongo import MongoClient
from bson import ObjectId

# LangChain / LangGraph
from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import AzureChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.checkpoint.memory import MemorySaver
from typing_extensions import TypedDict

# Local imports
from config import config
from utils.logger import get_logger

# Module logger
logger = get_logger(__name__)


# =============================================================================
# JSON ENCODER FOR MONGODB TYPES
# =============================================================================

class MongoJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


def serialize_doc(doc: Dict) -> Dict:
    return json.loads(json.dumps(doc, cls=MongoJSONEncoder))


# =============================================================================
# DATE HELPER
# =============================================================================

class DateHelper:
    """Extract and calculate dates from natural language."""
    
    @staticmethod
    def extract_date_range(query: str) -> Dict[str, Any]:
        """Extract date range from query like 'last 7 days', 'this month', etc."""
        query_lower = query.lower()
        today = datetime.now().replace(hour=23, minute=59, second=59, microsecond=999999)
        
        result = {
            'has_date': False,
            'start_date': None,
            'end_date': None,
            'phrase': None
        }
        
        # Pattern: "last N days"
        match = re.search(r'last\s+(\d+)\s+days?', query_lower)
        if match:
            days = int(match.group(1))
            result['start_date'] = (today - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = f"last {days} days"
            return result
        
        # Pattern: "last N weeks"
        match = re.search(r'last\s+(\d+)\s+weeks?', query_lower)
        if match:
            weeks = int(match.group(1))
            result['start_date'] = (today - timedelta(weeks=weeks)).replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = f"last {weeks} weeks"
            return result
        
        # Pattern: "last N months"
        match = re.search(r'last\s+(\d+)\s+months?', query_lower)
        if match:
            months = int(match.group(1))
            result['start_date'] = (today - timedelta(days=months * 30)).replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = f"last {months} months"
            return result
        
        # Pattern: "last week" (no number)
        if re.search(r'last\s+week', query_lower):
            result['start_date'] = (today - timedelta(weeks=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "last week"
            return result
        
        # Pattern: "last month" (no number)
        if re.search(r'last\s+month', query_lower):
            result['start_date'] = (today - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "last month"
            return result
        
        # Pattern: "this week"
        if 'this week' in query_lower:
            start_of_week = today - timedelta(days=today.weekday())
            result['start_date'] = start_of_week.replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "this week"
            return result
        
        # Pattern: "this month"
        if 'this month' in query_lower:
            result['start_date'] = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "this month"
            return result
        
        # Pattern: "today"
        if 'today' in query_lower:
            result['start_date'] = today.replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "today"
            return result
        
        # Pattern: "yesterday"
        if 'yesterday' in query_lower:
            yesterday = today - timedelta(days=1)
            result['start_date'] = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = yesterday.replace(hour=23, minute=59, second=59, microsecond=999999)
            result['has_date'] = True
            result['phrase'] = "yesterday"
            return result
        
        # Pattern: "recent" (default to last 7 days)
        if 'recent' in query_lower:
            result['start_date'] = (today - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "recent (last 7 days)"
            return result
        
        return result
    
    @staticmethod
    def get_date_field(query: str) -> str:
        """Determine which date field to use based on query."""
        query_lower = query.lower()
        if 'invoice' in query_lower:
            return 'invoiceDate'
        if 'delivery' in query_lower:
            return 'deliveryDate'
        if 'purchase' in query_lower:
            return 'purchaseDate'
        return 'orderDate'  # Default


# =============================================================================
# SCHEMA DISCOVERY
# =============================================================================

class SchemaDiscovery:
    def __init__(self, mongo_client: MongoClient, db_name: str, sample_count: int = 3):
        self.client = mongo_client
        self.db_name = db_name
        self.sample_count = sample_count
        self.schema_cache: Dict[str, Dict] = {}
        self.full_schema_text: str = ""
        self.collection_list: List[str] = []
    
    def discover_full_schema(self) -> str:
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
                    if not field.startswith('items['):  # Skip nested array details
                        schema_parts.append(f"      - {field}: {info['type']}")
                
                self.schema_cache[coll_name] = {'fields': field_info, 'count': count}
            
            self.full_schema_text = "\n".join(schema_parts)
            return self.full_schema_text
            
        except Exception as e:
            logger.error(f"Schema discovery error: {e}")
            return f"Error: {e}"
    
    def _analyze_fields(self, samples: List[Dict]) -> Dict[str, Dict]:
        field_info = {}
        for doc in samples:
            self._analyze_doc(doc, field_info, "")
        return field_info
    
    def _analyze_doc(self, doc: Dict, field_info: Dict, prefix: str):
        for key, value in doc.items():
            full_key = f"{prefix}.{key}" if prefix else key
            if full_key not in field_info:
                field_info[full_key] = {'type': self._get_type(value)}
    
    def _get_type(self, value: Any) -> str:
        if value is None: return "null"
        if isinstance(value, ObjectId): return "ObjectId"
        if isinstance(value, bool): return "boolean"
        if isinstance(value, int): return "integer"
        if isinstance(value, float): return "number"
        if isinstance(value, str): return "string"
        if isinstance(value, datetime): return "datetime"
        if isinstance(value, list): return "array"
        if isinstance(value, dict):
            if '$date' in value: return "datetime"
            if '$oid' in value: return "ObjectId"
            return "object"
        return type(value).__name__


# =============================================================================
# AGENT STATE
# =============================================================================

class AgentState(TypedDict):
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


# =============================================================================
# REACT AGENT
# =============================================================================

class ReActMongoAgent:
    def __init__(self):
        self.config = config
        self._initialize()
    
    def _initialize(self):
        # MongoDB
        self.mongo_client = MongoClient(
            self.config.mongodb.uri,
            serverSelectionTimeoutMS=self.config.mongodb.timeout_ms
        )
        self.mongo_client.admin.command('ping')
        self.db = self.mongo_client[self.config.mongodb.database_name]
        logger.info("✅ MongoDB connected")
        
        # Schema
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
        
        # Graph
        self.graph = self._build_graph()
        logger.info("✅ ReAct Agent ready")
    
    def _build_pipeline_with_dates(self, base_pipeline: List[Dict], date_info: Dict) -> List[Dict]:
        """Inject actual datetime objects into pipeline for date filtering."""
        if not date_info.get('has_date'):
            return base_pipeline
        
        # Check if pipeline already has date match
        has_date_match = False
        for stage in base_pipeline:
            if '$match' in stage:
                match_stage = stage['$match']
                if 'orderDate' in match_stage or 'invoiceDate' in match_stage:
                    has_date_match = True
                    # Replace string dates with actual datetime objects
                    for field in ['orderDate', 'invoiceDate', 'deliveryDate', 'createdAt']:
                        if field in match_stage:
                            if isinstance(match_stage[field], dict):
                                if '$gte' in match_stage[field]:
                                    match_stage[field]['$gte'] = date_info['start_date']
                                if '$lte' in match_stage[field]:
                                    match_stage[field]['$lte'] = date_info['end_date']
        
        return base_pipeline
    
    def _get_system_prompt(self, date_info: Dict = None) -> str:
        today = datetime.now()
        
        date_section = ""
        if date_info and date_info.get('has_date'):
            date_section = f"""
## ⚠️ DATE FILTER REQUIRED ⚠️
User asked about: "{date_info.get('phrase')}"
Start: {date_info['start_date'].strftime('%Y-%m-%d')}
End: {date_info['end_date'].strftime('%Y-%m-%d')}

Your FIRST pipeline stage MUST be:
{{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}}

The system will replace DATE_START and DATE_END with actual dates.
"""
        
        return f"""You are a MongoDB aggregation expert.

## TODAY'S DATE: {today.strftime('%Y-%m-%d')}
{date_section}

## DATABASE SCHEMA
{self.schema_text}

## CRITICAL FIELD MAPPINGS
- Sales amount: "grandTotal" (NOT totalAmount)
- Date field: "orderDate" (for sales orders)
- Order ID: "orderNumber"

## RESPONSE FORMAT (JSON ONLY)
{{
  "thought": "brief reasoning",
  "collection": "collection_name",
  "pipeline": [...]
}}

## COMMON PATTERNS

### Highest/Largest Sales (with date filter):
[
  {{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}},
  {{"$sort": {{"grandTotal": -1}}}},
  {{"$limit": 1}}
]

### Highest/Largest Sales (no date):
[
  {{"$sort": {{"grandTotal": -1}}}},
  {{"$limit": 1}}
]

### Count by status:
[
  {{"$group": {{"_id": "$status", "count": {{"$sum": 1}}}}}}
]

## RULES
1. For "highest/largest/maximum sales" → sort grandTotal descending, limit 1
2. For date queries → ALWAYS include $match with orderDate FIRST
3. Use "DATE_START" and "DATE_END" as placeholders for dates
4. Collection for sales: "salesorders"

RESPOND WITH VALID JSON ONLY. NO MARKDOWN."""
    
    def _get_retry_prompt(self, state: AgentState) -> str:
        return f"""Query failed. Fix it.

Error: {state['error_message'] or 'No results'}
Question: {state['user_query']}
Previous pipeline: {json.dumps(state['generated_pipeline'], default=str)}

Common fixes:
- Use "grandTotal" for sales amount (NOT totalAmount)
- Use "orderDate" for dates
- Include date $match as FIRST stage if date mentioned
- Use DATE_START and DATE_END placeholders

JSON ONLY."""
    
    def _parse_response(self, text: str) -> Optional[Dict]:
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
        except:
            return None
    
    def _inject_dates(self, pipeline: List[Dict], date_info: Dict) -> List[Dict]:
        """Replace date placeholders with actual datetime objects."""
        if not date_info.get('has_date'):
            return pipeline
        
        def replace_dates(obj):
            if isinstance(obj, dict):
                new_dict = {}
                for k, v in obj.items():
                    if v == "DATE_START":
                        new_dict[k] = date_info['start_date']
                    elif v == "DATE_END":
                        new_dict[k] = date_info['end_date']
                    elif isinstance(v, str) and 'DATE_START' in v:
                        new_dict[k] = date_info['start_date']
                    elif isinstance(v, str) and 'DATE_END' in v:
                        new_dict[k] = date_info['end_date']
                    else:
                        new_dict[k] = replace_dates(v)
                return new_dict
            elif isinstance(obj, list):
                return [replace_dates(item) for item in obj]
            return obj
        
        return replace_dates(pipeline)
    
    # =========================================================================
    # GRAPH NODES
    # =========================================================================
    
    def think_node(self, state: AgentState) -> AgentState:
        attempt = state['current_attempt']
        logger.info(f"🧠 Attempt {attempt}/{state['max_attempts']}")
        
        try:
            # Extract date info
            date_info = DateHelper.extract_date_range(state['user_query'])
            state['date_info'] = date_info
            
            if date_info['has_date']:
                logger.info(f"📅 Date: {date_info['phrase']} -> {date_info['start_date']} to {date_info['end_date']}")
            
            # Build prompt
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
            
            # Get LLM response
            response = self.llm.invoke(messages)
            parsed = self._parse_response(response.content)
            
            if parsed:
                state['thought'] = parsed.get('thought', '')
                state['selected_collection'] = parsed.get('collection', '')
                
                # Inject actual dates into pipeline
                pipeline = parsed.get('pipeline', [])
                pipeline = self._inject_dates(pipeline, date_info)
                state['generated_pipeline'] = pipeline
                
                state['error_message'] = ''
                logger.info(f"📁 Collection: {state['selected_collection']}")
                logger.info(f"📝 Pipeline: {pipeline}")
            else:
                state['error_message'] = "Failed to parse LLM response"
                
        except Exception as e:
            state['error_message'] = str(e)
            logger.error(f"❌ Think error: {e}")
        
        return state
    
    def execute_node(self, state: AgentState) -> AgentState:
        logger.info(f"🔍 Executing query...")
        
        try:
            if not state['selected_collection'] or not state['generated_pipeline']:
                state['error_message'] = "No collection or pipeline"
                state['query_result'] = []
                state['result_count'] = 0
                return state
            
            collection = self.db[state['selected_collection']]
            results = list(collection.aggregate(state['generated_pipeline'], allowDiskUse=True))
            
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
        has_results = state['result_count'] > 0
        has_error = bool(state['error_message'])
        
        if has_results and not has_error:
            state['is_complete'] = True
            logger.info(f"✅ Success!")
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
        if state['result_count'] > 0:
            parts = [f"*Your Question:* {state['user_query']}"]
            
            if state.get('date_info', {}).get('has_date'):
                di = state['date_info']
                parts.append(f"*Date Range:* {di['start_date'].strftime('%Y-%m-%d')} to {di['end_date'].strftime('%Y-%m-%d')}")
            
            parts.append(f"*Found {state['result_count']} result(s):*\n")
            
            for i, doc in enumerate(state['query_result'][:10], 1):
                parts.append(f"━━━ Result {i} ━━━")
                self._format_doc(doc, parts)
                parts.append("")
            
            state['final_response'] = "\n".join(parts)
        elif state['error_message']:
            state['final_response'] = f"❌ Error: {state['error_message']}"
        else:
            state['final_response'] = "❌ No results found after all attempts."
        
        return state
    
    def _format_doc(self, doc: Dict, parts: List[str], indent: int = 0):
        prefix = "  " * indent
        skip_fields = ['_id', '__v', 'items', 'createdBy', 'quotation', 'quotations', 'customer']
        
        for key, value in doc.items():
            if key in skip_fields or key.startswith('_'):
                continue
            
            display_key = re.sub(r'([A-Z])', r' \1', key).strip().title()
            
            if isinstance(value, dict):
                if '$date' in value:
                    try:
                        dt = datetime.fromisoformat(value['$date'].replace('Z', ''))
                        parts.append(f"{prefix}*{display_key}:* {dt.strftime('%Y-%m-%d %H:%M')}")
                    except:
                        parts.append(f"{prefix}*{display_key}:* {value['$date']}")
                elif '$oid' not in value:
                    parts.append(f"{prefix}*{display_key}:*")
                    self._format_doc(value, parts, indent + 1)
            elif isinstance(value, list):
                parts.append(f"{prefix}*{display_key}:* [{len(value)} items]")
            elif isinstance(value, float):
                parts.append(f"{prefix}*{display_key}:* {value:,.2f}")
            elif isinstance(value, int):
                parts.append(f"{prefix}*{display_key}:* {value:,}")
            else:
                parts.append(f"{prefix}*{display_key}:* {value}")
    
    def _should_retry(self, state: AgentState) -> str:
        return "format" if state['is_complete'] else "retry"
    
    def _build_graph(self) -> StateGraph:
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
    
    def chat(self, query: str, thread_id: str = "default") -> str:
        if self._is_greeting(query):
            return self._get_greeting()
        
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
            'date_info': {}
        }
        
        try:
            result = self.graph.invoke(
                initial_state,
                config=RunnableConfig(configurable={"thread_id": thread_id})
            )
            return result['final_response']
        except Exception as e:
            logger.error(f"Chat error: {e}", exc_info=True)
            return f"❌ Error: {str(e)}"
    
    def _is_greeting(self, query: str) -> bool:
        greetings = ['hello', 'hi', 'hey', 'help', 'start', 'menu']
        return any(g in query.lower() for g in greetings) and len(query.split()) <= 5
    
    def _get_greeting(self) -> str:
        today = datetime.now().strftime('%Y-%m-%d')
        return f"""Hello! 👋 I'm your *MongoDB Assistant*.

📅 Today: {today}

*Example queries:*
• "Show all sales orders"
• "Highest sales in last 7 days"
• "Orders from this month"n
• "Find order SO25120034"

What would you like to know?"""


# Alias
MongoDBChatbot = ReActMongoAgent


if __name__ == "__main__":
    print("\n🤖 MongoDB ReAct Chatbot\n")
    agent = ReActMongoAgent()
    print("✅ Ready! Type 'exit' to quit.\n")
    
    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() == 'exit':
            break
        
        response = agent.chat(user_input, thread_id=f"cli_{uuid.uuid4().hex[:8]}")
        print(f"\nAssistant: {response}\n")