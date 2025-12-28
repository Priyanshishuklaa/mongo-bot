"""
ReAct MongoDB Agent
===================

The main agent that converts natural language to MongoDB queries.

Features:
- Self-correcting query generation (retries on failure)
- Date-aware queries
- Array unwinding for nested data
- Cross-collection lookups
- LangGraph-based state machine
"""

import json
import re
from typing import Any, Dict, List, Optional
from datetime import datetime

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
from core.response_formatter import ResponseFormatter

logger = get_logger(__name__)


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


# =============================================================================
# REACT AGENT
# =============================================================================

class ReActMongoAgent:
    """
    ReAct Agent for MongoDB natural language queries.
    
    Uses a Think -> Execute -> Evaluate -> Retry/Format loop
    to generate and correct MongoDB aggregation pipelines.
    """
    
    def __init__(self):
        """Initialize the agent with all dependencies."""
        self.config = config
        self._initialize()
    
    def _initialize(self):
        """Initialize MongoDB, Schema, LLM, and Graph."""
        # MongoDB connection
        self.mongo_client = MongoClient(
            self.config.mongodb.uri,
            serverSelectionTimeoutMS=self.config.mongodb.timeout_ms
        )
        self.mongo_client.admin.command('ping')
        self.db = self.mongo_client[self.config.mongodb.database_name]
        logger.info("✅ MongoDB connected")
        
        # Schema discovery
        self.schema = SchemaDiscovery(
            self.mongo_client,
            self.config.mongodb.database_name,
            self.config.agent.sample_docs_count
        )
        self.schema_manager = self.schema  # Alias for compatibility
        self.schema_text = self.schema.discover_full_schema()
        
        # LLM initialization
        self.llm = AzureChatOpenAI(
            azure_endpoint=self.config.azure_openai.endpoint,
            api_key=self.config.azure_openai.api_key,
            api_version=self.config.azure_openai.api_version,
            deployment_name=self.config.azure_openai.deployment,
            temperature=self.config.azure_openai.temperature,
            max_tokens=self.config.azure_openai.max_tokens
        )
        logger.info("✅ LLM initialized")
        
        # Response formatter (LLM-powered)
        self.response_formatter = ResponseFormatter(self.llm)
        logger.info("✅ Response formatter initialized")
        
        # Build state graph
        self.graph = self._build_graph()
        logger.info("✅ ReAct Agent ready")
    
    # =========================================================================
    # PROMPT GENERATION
    # =========================================================================
    
    def _get_system_prompt(self, date_info: Dict = None) -> str:
        """Generate system prompt with schema and date context."""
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
        
        return f"""You are a MongoDB aggregation expert. Convert natural language to MongoDB aggregation pipelines.

## TODAY'S DATE: {today.strftime('%Y-%m-%d')}
{date_section}

## DATABASE SCHEMA
{self.schema_text}

## RESPONSE FORMAT (JSON ONLY)
{{
  "thought": "brief reasoning about what pipeline stages are needed",
  "collection": "collection_name",
  "pipeline": [...]
}}

## CRITICAL FIELD MAPPINGS

### Sales Orders (salesorders):
- Amount field: "grandTotal"
- Date field: "orderDate"
- ID field: "orderNumber"
- Customer name: "customerName" (embedded, NOT in separate collection!)
- Items array: "items" (contains product, quantity, totalAmount)

### Purchase Invoices (purchaseinvoices):
- Amount field: "grandTotal"
- Date field: "invoiceDate"
- ID field: "invoiceNumber"
- Supplier name: "supplierName" (embedded, NOT in separate collection!)
- Items array: "items" (contains productName, productCode, quantity, totalAmount)

### Products (products):
- Has "category" field
- ID field: "productCode" or "_id"

### IMPORTANT: Customer/Supplier Data Location
- Customer data is EMBEDDED in salesorders (field: customerName)
- Supplier data is EMBEDDED in purchaseinvoices (field: supplierName)
- There is NO separate "customers" collection - search in salesorders instead!
- There is NO separate "suppliers" collection - search in purchaseinvoices instead!

## IMPORTANT PIPELINE PATTERNS

### 1. Find customer by name (search in salesorders, NOT customers!):
[
  {{"$match": {{"customerName": {{"$regex": "SEARCH_TERM", "$options": "i"}}}}}},
  {{"$limit": 10}}
]

### 2. Find all orders for a customer:
[
  {{"$match": {{"customerName": {{"$regex": "AARAF", "$options": "i"}}}}}},
  {{"$project": {{"orderNumber": 1, "customerName": 1, "grandTotal": 1, "orderDate": 1, "status": 1}}}}
]

### 3. Find supplier by name (search in purchaseinvoices):
[
  {{"$match": {{"supplierName": {{"$regex": "SEARCH_TERM", "$options": "i"}}}}}},
  {{"$limit": 10}}
]

### 4. Filter by specific ID:
[
  {{"$match": {{"invoiceNumber": "IPI25120001"}}}}
]

### 5. Group items by field (REQUIRES $unwind first!):
When grouping data from an array (like items), you MUST use $unwind first:
[
  {{"$match": {{"invoiceNumber": "IPI25120001"}}}},
  {{"$unwind": "$items"}},
  {{"$group": {{"_id": "$items.productName", "totalValue": {{"$sum": "$items.totalAmount"}}}}}}
]

### 6. Group by product category (with $lookup to products):
[
  {{"$match": {{"invoiceNumber": "IPI25120001"}}}},
  {{"$unwind": "$items"}},
  {{"$lookup": {{
    "from": "products",
    "localField": "items.product",
    "foreignField": "_id",
    "as": "productInfo"
  }}}},
  {{"$unwind": {{"path": "$productInfo", "preserveNullAndEmptyArrays": true}}}},
  {{"$group": {{
    "_id": {{"$ifNull": ["$productInfo.category", "Uncategorized"]}},
    "totalPurchaseValue": {{"$sum": "$items.totalAmount"}}
  }}}},
  {{"$project": {{"category": "$_id", "totalPurchaseValue": 1, "_id": 0}}}}
]

### 7. Highest/Maximum value:
[
  {{"$sort": {{"grandTotal": -1}}}},
  {{"$limit": 1}}
]

### 8. Highest with date filter:
[
  {{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}},
  {{"$sort": {{"grandTotal": -1}}}},
  {{"$limit": 1}}
]

### 9. Count/Sum grouped by status:
[
  {{"$group": {{"_id": "$status", "count": {{"$sum": 1}}, "total": {{"$sum": "$grandTotal"}}}}}}
]

### 10. Get unique/distinct customers:
[
  {{"$group": {{"_id": "$customerName"}}}},
  {{"$project": {{"_id": 0, "customerName": "$_id"}}}},
  {{"$sort": {{"customerName": 1}}}}
]

### 11. Search with partial text (case-insensitive):
[
  {{"$match": {{"customerName": {{"$regex": "PARTIAL_TEXT", "$options": "i"}}}}}}
]

### 7. Sum items in an array:
[
  {{"$match": {{"invoiceNumber": "IPI25120001"}}}},
  {{"$unwind": "$items"}},
  {{"$group": {{"_id": null, "totalValue": {{"$sum": "$items.totalAmount"}}}}}}
]

### 8. Top N products by quantity sold (with date filter):
[
  {{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}},
  {{"$unwind": "$items"}},
  {{"$match": {{"items.productName": {{"$ne": null}}, "items.productCode": {{"$ne": null}}}}}},
  {{"$group": {{
    "_id": {{"productCode": "$items.productCode", "productName": "$items.productName"}},
    "totalQuantitySold": {{"$sum": "$items.quantity"}}
  }}}},
  {{"$sort": {{"totalQuantitySold": -1}}}},
  {{"$limit": 3}},
  {{"$project": {{
    "_id": 0,
    "productCode": "$_id.productCode",
    "productName": "$_id.productName",
    "totalQuantitySold": 1
  }}}}
]

### 9. Top N customers by sales:
[
  {{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}},
  {{"$match": {{"customerName": {{"$ne": null}}}}}},
  {{"$group": {{
    "_id": "$customerName",
    "totalSales": {{"$sum": "$grandTotal"}},
    "orderCount": {{"$sum": 1}}
  }}}},
  {{"$sort": {{"totalSales": -1}}}},
  {{"$limit": 5}},
  {{"$project": {{
    "_id": 0,
    "customerName": "$_id",
    "totalSales": 1,
    "orderCount": 1
  }}}}
]

### 10. Multiple conditions (status + date + amount):
[
  {{"$match": {{
    "status": "confirmed",
    "orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}},
    "grandTotal": {{"$gt": 500}}
  }}}}
]

### 11. Multiple conditions with OR:
[
  {{"$match": {{
    "$or": [
      {{"status": "confirmed"}},
      {{"status": "pending"}}
    ]
  }}}}
]

### 12. Exclude specific status (NOT equal):
[
  {{"$match": {{"status": {{"$ne": "delivered"}}}}}}
]

### 13. Filter by amount range:
[
  {{"$match": {{"grandTotal": {{"$gte": 100, "$lte": 1000}}}}}}
]

### 14. Filter where field is empty/null:
[
  {{"$match": {{
    "$or": [
      {{"paymentStatus": null}},
      {{"paymentStatus": ""}},
      {{"paymentStatus": {{"$exists": false}}}}
    ]
  }}}}
]

### 15. Average calculation:
[
  {{"$match": {{"orderDate": {{"$gte": "DATE_START", "$lte": "DATE_END"}}}}}},
  {{"$group": {{
    "_id": null,
    "averageOrderValue": {{"$avg": "$grandTotal"}},
    "totalOrders": {{"$sum": 1}},
    "totalSales": {{"$sum": "$grandTotal"}}
  }}}},
  {{"$project": {{
    "_id": 0,
    "averageOrderValue": {{"$round": ["$averageOrderValue", 2]}},
    "totalOrders": 1,
    "totalSales": 1
  }}}}
]

### 16. Filter by payment status (due/pending/paid):
[
  {{"$match": {{"paymentStatus": "pending"}}}}
]
**IMPORTANT - Payment Status Value Mapping:**
- User says "due", "unpaid", "outstanding", "not paid", "pending" → Use "pending"
- User says "paid", "completed", "settled" → Use "paid" (if exists)
- User says "empty", "blank", "no status" → Use "" (empty string)
- The ONLY values in this database are: "pending" and "" (empty string)
- ALWAYS use lowercase values!

### 17. Get distinct values of a field (to check what values exist):
[
  {{"$group": {{"_id": "$paymentStatus"}}}},
  {{"$project": {{"_id": 0, "paymentStatus": "$_id"}}}}
]

### 18. Simple field filter (ANY field = value):
[
  {{"$match": {{"fieldName": "value"}}}}
]
Use this pattern for simple "where X is Y" queries.

## CRITICAL RULES

1. **For array fields (items, payments, etc.)**: ALWAYS use $unwind before $group
2. **For "group by category"**: Use $lookup to join with products collection first
3. **For highest/largest/maximum**: Use $sort with -1 (descending) + $limit 1
4. **For date filtering**: Use DATE_START and DATE_END placeholders
5. **Always check field paths**: Use "items.totalAmount" not just "totalAmount" for nested fields
6. **For grouping results**: Add $project at end to rename _id to meaningful name
7. **IMPORTANT - Filter null values**: Before grouping, add $match to exclude null values:
   {{"$match": {{"items.productName": {{"$ne": null}}}}}}
8. **For "top N" queries**: Use $sort + $limit after $group
9. **For "find customer"**: Search in SALESORDERS collection using customerName field with $regex
10. **For "find supplier"**: Search in PURCHASEINVOICES collection using supplierName field with $regex
11. **For partial name search**: Use $regex with $options: "i" for case-insensitive
12. **For multiple conditions**: Combine ALL conditions in a SINGLE $match stage
13. **For "above/greater than X"**: Use {{"$gt": X}}
14. **For "below/less than X"**: Use {{"$lt": X}}
15. **For "except/not/exclude X"**: Use {{"$ne": "X"}}
16. **For "average"**: Use {{"$avg": "$fieldName"}} in $group stage
17. **For empty/null fields**: Use {{"$or": [{{"field": null}}, {{"field": ""}}]}}
18. **For status/paymentStatus queries**: 
    - "due", "unpaid", "outstanding", "not paid" → USE "pending"
    - "paid", "completed", "settled" → USE "paid"
    - "empty", "blank" → USE "" (empty string)
    - ACTUAL VALUES IN DB: "pending", "" (empty only!)
    - Use LOWERCASE values always!
19. **For "where X is Y" queries**: Simple {{"$match": {{"fieldName": "value"}}}}
20. **IMPORTANT**: Check the schema for exact field names and sample values!

## COMBINING MULTIPLE CONDITIONS
When user asks for multiple filters like "confirmed orders from last week with total above 500":
- Combine ALL conditions in ONE $match stage
- Example: {{"$match": {{"status": "confirmed", "orderDate": {{"$gte": "DATE_START"}}, "grandTotal": {{"$gt": 500}}}}}}
- Do NOT use multiple separate $match stages for simple AND conditions

## COMMON MISTAKES TO AVOID
- DON'T search for customers in a "customers" collection - it doesn't exist! Search in salesorders.
- DON'T search for suppliers in a "suppliers" collection - search in purchaseinvoices instead.
- DON'T group array items without $unwind first
- DON'T use "totalAmount" when you need "items.totalAmount"
- DON'T forget $lookup when grouping by category (category is in products collection)
- DON'T use "category" directly - it's in the products collection, not in invoice items
- DON'T forget to filter out null/empty values before grouping - add $match with $ne: null

RESPOND WITH VALID JSON ONLY. NO MARKDOWN BLOCKS."""
    
    def _get_retry_prompt(self, state: AgentState) -> str:
        """Generate retry prompt after failure."""
        return f"""Previous query failed or returned incorrect results.

Error: {state['error_message'] or 'No results or wrong results'}
Question: {state['user_query']}
Previous pipeline: {json.dumps(state['generated_pipeline'], default=str, indent=2)}

ANALYZE THE ERROR AND FIX:

1. If grouping array items → Did you use $unwind first?
2. If grouping by category → Did you $lookup to products collection?
3. If accessing nested fields → Did you use correct path like "items.totalAmount"?
4. If no results → Is the $match filter correct?

COMMON FIXES:
- Add {{"$unwind": "$items"}} before grouping items
- Add $lookup to products if grouping by category
- Use correct field paths: "items.productName", "items.totalAmount"
- Check invoiceNumber/orderNumber exact match

Generate a corrected pipeline. JSON ONLY."""
    
    # =========================================================================
    # HELPER METHODS
    # =========================================================================
    
    def _parse_response(self, text: str) -> Optional[Dict]:
        """Parse JSON from LLM response."""
        try:
            text = text.strip()
            
            # Remove markdown code blocks
            if "```" in text:
                match = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
                if match:
                    text = match.group(1)
            
            # Find JSON object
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
        """THINK: Analyze query and generate MongoDB pipeline."""
        attempt = state['current_attempt']
        logger.info(f"🧠 Attempt {attempt}/{state['max_attempts']}")
        
        try:
            # Extract date info
            date_info = DateHelper.extract_date_range(state['user_query'])
            state['date_info'] = date_info
            
            if date_info['has_date']:
                logger.info(f"📅 Date: {date_info['phrase']} -> {date_info['start_date'].strftime('%Y-%m-%d')} to {date_info['end_date'].strftime('%Y-%m-%d')}")
            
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
                logger.info(f"📝 Pipeline: {json.dumps(parsed.get('pipeline', []), default=str)}")
            else:
                state['error_message'] = "Failed to parse LLM response"
                
        except Exception as e:
            state['error_message'] = str(e)
            logger.error(f"❌ Think error: {e}")
        
        return state
    
    def execute_node(self, state: AgentState) -> AgentState:
        """EXECUTE: Run MongoDB aggregation pipeline."""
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
        """EVALUATE: Check if results are satisfactory."""
        has_results = state['result_count'] > 0
        has_error = bool(state['error_message'])
        
        # Check for suspicious results
        suspicious_result = False
        
        if has_results:
            # Check if all numeric values are 0 (might indicate wrong aggregation)
            if state['result_count'] == 1:
                result = state['query_result'][0]
                numeric_values = [v for v in result.values() if isinstance(v, (int, float)) and v == 0]
                if len(numeric_values) > 0 and 'group' in state['user_query'].lower():
                    suspicious_result = True
                    state['error_message'] = "Result shows 0 values - likely missing $unwind for array"
            
            # Check for results with missing key fields (null _id in grouping)
            if state['result_count'] > 1:
                for result in state['query_result']:
                    # Check if result has very few fields compared to others
                    field_count = len([k for k, v in result.items() if v is not None and v != ''])
                    if field_count < 2:
                        suspicious_result = True
                        state['error_message'] = "Some results have missing fields - add $match to filter null values before $group"
                        break
                    
                    # Check for null values in key fields
                    for key, value in result.items():
                        if value is None and key not in ['_id']:
                            suspicious_result = True
                            state['error_message'] = f"Null value found in '{key}' - add $match with $ne: null before grouping"
                            break
        
        if has_results and not has_error and not suspicious_result:
            state['is_complete'] = True
            logger.info("✅ Success!")
        else:
            if state['current_attempt'] < state['max_attempts']:
                state['is_complete'] = False
                state['current_attempt'] += 1
                logger.info(f"🔄 Retry {state['current_attempt']} - {state['error_message']}")
            else:
                state['is_complete'] = True
                logger.info("⚠️ Max attempts reached")
        
        return state
    
    def format_node(self, state: AgentState) -> AgentState:
        """FORMAT: Create user-friendly response using LLM."""
        
        # Use LLM-powered formatter for natural responses
        formatted_response = self.response_formatter.format_response(
            user_query=state['user_query'],
            results=state['query_result'],
            result_count=state['result_count'],
            collection=state['selected_collection'],
            date_info=state.get('date_info'),
            error=state['error_message'] if state['error_message'] and state['result_count'] == 0 else None
        )
        
        state['final_response'] = formatted_response
        return state
    
    def _format_doc(self, doc: Dict, parts: List[str], indent: int = 0):
        """Format a document for display."""
        prefix = "  " * indent
        skip_fields = ['_id', '__v', 'items', 'createdBy', 'quotation', 'quotations', 
                       'customer', 'payments', 'purchaseOrder', 'purchaseOrders',
                       'goodsReceipt', 'goodsReceipts', 'supplier', 'product']
        
        for key, value in doc.items():
            if key in skip_fields or key.startswith('_'):
                continue
            
            # Convert camelCase to Title Case
            display_key = re.sub(r'([A-Z])', r' \1', key).strip().title()
            
            # Handle None, empty string, or whitespace-only values
            if value is None or (isinstance(value, str) and value.strip() == ''):
                parts.append(f"{prefix}*{display_key}:* N/A")
                continue
            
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
                if len(value) == 0:
                    parts.append(f"{prefix}*{display_key}:* [empty]")
                else:
                    parts.append(f"{prefix}*{display_key}:* [{len(value)} items]")
            elif isinstance(value, float):
                parts.append(f"{prefix}*{display_key}:* {value:,.2f}")
            elif isinstance(value, int):
                parts.append(f"{prefix}*{display_key}:* {value:,}")
            elif isinstance(value, bool):
                parts.append(f"{prefix}*{display_key}:* {'Yes' if value else 'No'}")
            else:
                # Handle string values
                str_value = str(value).strip()
                if str_value == '':
                    parts.append(f"{prefix}*{display_key}:* N/A")
                else:
                    parts.append(f"{prefix}*{display_key}:* {str_value}")
    
    def _should_retry(self, state: AgentState) -> str:
        """Decide whether to retry or format response."""
        return "format" if state['is_complete'] else "retry"
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state machine."""
        builder = StateGraph(AgentState)
        
        # Add nodes
        builder.add_node("think", self.think_node)
        builder.add_node("execute", self.execute_node)
        builder.add_node("evaluate", self.evaluate_node)
        builder.add_node("format", self.format_node)
        
        # Add edges
        builder.add_edge(START, "think")
        builder.add_edge("think", "execute")
        builder.add_edge("execute", "evaluate")
        builder.add_conditional_edges(
            "evaluate",
            self._should_retry,
            {"retry": "think", "format": "format"}
        )
        builder.add_edge("format", END)
        
        return builder.compile(checkpointer=MemorySaver())
    
    # =========================================================================
    # PUBLIC INTERFACE
    # =========================================================================
    
    def chat(self, query: str, thread_id: str = "default") -> str:
        """
        Process a user query and return response.
        
        Args:
            query: Natural language question
            thread_id: Session identifier for conversation memory
        
        Returns:
            Formatted response string
        """
        # Handle greetings
        if self._is_greeting(query):
            return self._get_greeting()
        
        # Handle meta queries (about database structure)
        meta_response = self._handle_meta_query(query)
        if meta_response:
            return meta_response
        
        # Validate if it's a database query
        is_valid, invalid_response = self._is_valid_db_query(query)
        if not is_valid:
            return invalid_response
        
        # Initialize state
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
    
    def _handle_meta_query(self, query: str) -> Optional[str]:
        """
        Handle meta queries about database structure.
        
        Args:
            query: User query
        
        Returns:
            Response string if meta query, None otherwise
        """
        query_lower = query.lower().strip()
        
        # Collection names query
        collection_patterns = [
            'collection name', 'collection list', 'list collection',
            'show collection', 'all collection', 'give collection',
            'what collection', 'which collection', 'available collection',
            'database structure', 'db structure', 'schema',
            'what tables', 'show tables', 'list tables'
        ]
        
        if any(pattern in query_lower for pattern in collection_patterns):
            collections = self.schema.collection_list
            
            if not collections:
                return "❌ No collections found in the database."
            
            lines = [f"📁 *Database Collections* ({len(collections)} total)\n"]
            for i, coll in enumerate(sorted(collections), 1):
                # Get document count if available
                count = self.schema.get_collection_count(coll)
                if count > 0:
                    lines.append(f"{i}. *{coll}* ({count:,} docs)")
                else:
                    lines.append(f"{i}. *{coll}*")
            
            lines.append("\n💡 Ask about any collection, e.g., \"show all salesorders\"")
            return "\n".join(lines)
        
        # Field names for a specific collection
        field_patterns = [
            r'fields?\s+(?:in|of|for)\s+(\w+)',
            r'(\w+)\s+fields?',
            r'structure\s+(?:of|for)\s+(\w+)',
            r'what.+(?:in|inside)\s+(\w+)',
        ]
        
        for pattern in field_patterns:
            match = re.search(pattern, query_lower)
            if match:
                coll_name = match.group(1)
                # Find matching collection
                matching = [c for c in self.schema.collection_list if coll_name in c.lower()]
                if matching:
                    coll = matching[0]
                    fields = self.schema.get_collection_fields(coll)
                    if fields:
                        lines = [f"📋 *Fields in {coll}*\n"]
                        for field in sorted(fields)[:30]:  # Limit to 30 fields
                            if not field.startswith('_'):
                                lines.append(f"• {field}")
                        if len(fields) > 30:
                            lines.append(f"\n... and {len(fields) - 30} more fields")
                        return "\n".join(lines)
        
        # Database info
        if any(x in query_lower for x in ['database name', 'db name', 'which database', 'what database']):
            db_name = self.config.mongodb.database_name
            coll_count = len(self.schema.collection_list)
            return f"🗄️ *Database:* {db_name}\n📁 *Collections:* {coll_count}"
        
        return None
    
    def _is_greeting(self, query: str) -> bool:
        """Check if query is a greeting."""
        query_lower = query.lower().strip()
        
        # Exact match greetings (single word)
        exact_greetings = ['hello', 'hi', 'hey', 'help', 'start', 'menu', 'hola']
        
        # Check if query is ONLY a greeting word
        if query_lower in exact_greetings:
            return True
        
        # Check for greeting at start followed by punctuation or short phrase
        greeting_patterns = [
            r'^hello[!\s,]*$',
            r'^hi[!\s,]*$',
            r'^hey[!\s,]*$',
            r'^help[!\s]*$',
            r'^help me[!\s]*$',
            r'^hello there[!\s]*$',
            r'^hi there[!\s]*$',
        ]
        
        for pattern in greeting_patterns:
            if re.match(pattern, query_lower):
                return True
        
        return False
    
    def _is_valid_db_query(self, query: str) -> tuple[bool, str]:
        """
        Check if query is a valid database-related question.
        
        Returns:
            tuple: (is_valid, message_if_invalid)
        """
        query_lower = query.lower().strip()
        
        # Generic/casual phrases that are NOT database queries
        casual_phrases = [
            'thank', 'thanks', 'thank you', 'thx',
            'ok', 'okay', 'fine', 'good', 'great', 'nice', 'cool', 'awesome',
            'i appreciate', 'appreciate it', 'appreciated',
            'bye', 'goodbye', 'see you', 'later',
            'yes', 'no', 'yeah', 'nope', 'yep',
            'how are you', 'what\'s up', 'whats up', 'sup',
            'who are you', 'what are you', 'what can you do',
            'good morning', 'good afternoon', 'good evening', 'good night',
            'please', 'sorry', 'excuse me',
            'lol', 'haha', 'hmm', 'wow',
            'i see', 'got it', 'understood', 'alright',
            'nevermind', 'never mind', 'forget it',
            'what', 'why', 'how', 'when', 'where',  # Single word questions
        ]
        
        # Check for exact casual phrases
        for phrase in casual_phrases:
            if query_lower == phrase or query_lower == phrase + '!' or query_lower == phrase + '.':
                return False, self._get_casual_response(query_lower)
        
        # Check if query starts with casual phrase
        for phrase in casual_phrases:
            if query_lower.startswith(phrase + ' ') and len(query_lower) < 30:
                return False, self._get_casual_response(query_lower)
        
        # Check for minimum query characteristics for database query
        db_keywords = [
            'show', 'find', 'get', 'list', 'display', 'fetch',
            'search', 'query', 'select', 'retrieve', 'give',
            'total', 'sum', 'count', 'average', 'avg', 'max', 'min',
            'highest', 'lowest', 'largest', 'smallest', 'top', 'bottom',
            'group', 'grouped', 'aggregate',
            'order', 'invoice', 'customer', 'product', 'supplier', 'purchase', 'sales',
            'last', 'this', 'recent', 'today', 'yesterday', 'week', 'month', 'year',
            'status', 'paid', 'pending', 'confirmed', 'delivered', 'draft',
            'between', 'from', 'before', 'after', 'since',
            'all', 'every', 'each',
            'above', 'below', 'greater', 'less', 'more', 'over', 'under',
            'except', 'exclude', 'without', 'not',
            'empty', 'null', 'missing', 'blank',
            'where', 'with', 'having',
            # Follow-up keywords
            'you missed', 'what about', 'second', 'third', 'first', 'other',
            'rest', 'remaining', 'also', 'too', 'kit',
        ]
        
        # Check for follow-up questions (should be treated as valid)
        follow_up_indicators = [
            'you missed', 'what about', 'and the', 'also show',
            'why not', 'second', 'third', 'first', 'other', 'rest',
            'more details', 'explain', 'which one', 'that one', 'this one',
            'missing', 'forgot', 'didn\'t show', 'not showing', 'where is'
        ]
        
        is_follow_up = any(indicator in query_lower for indicator in follow_up_indicators)
        if is_follow_up:
            return True, ""  # Allow follow-up questions
        
        # Check if query has any database-related keywords
        has_db_keyword = any(kw in query_lower for kw in db_keywords)
        
        # Also check for collection names
        collection_keywords = ['salesorder', 'purchaseorder', 'invoice', 'customer', 'product', 'supplier', 'receipt', 'return']
        has_collection_ref = any(kw in query_lower for kw in collection_keywords)
        
        if not has_db_keyword and not has_collection_ref:
            # Query doesn't seem to be about database
            return False, self._get_not_db_query_response()
        
        return True, ""
    
    def _get_casual_response(self, query: str) -> str:
        """Return response for casual/social messages."""
        query_lower = query.lower()
        
        if any(word in query_lower for word in ['thank', 'thx', 'appreciate']):
            return "You're welcome! 😊 Feel free to ask any questions about your database.\n\n*Example:* \"Show highest sales this month\""
        
        if any(word in query_lower for word in ['bye', 'goodbye', 'see you', 'later']):
            return "Goodbye! 👋 Come back anytime you need help with your data."
        
        if any(word in query_lower for word in ['how are you', 'what\'s up', 'whats up']):
            return "I'm doing great, thanks for asking! 🤖\n\nI'm here to help you query your MongoDB database. Try asking something like:\n• \"Show all sales orders\"\n• \"Highest sales this month\""
        
        if any(word in query_lower for word in ['who are you', 'what are you', 'what can you do']):
            return self._get_greeting()
        
        return self._get_not_db_query_response()
    
    def _get_not_db_query_response(self) -> str:
        """Return response when query is not database-related."""
        return """🤔 I'm not sure what you're looking for.

I'm a *MongoDB Database Assistant* - I can help you query your business data!

*Try asking questions like:*
• "Show all sales orders"
• "Highest sales in last 7 days"
• "Find invoice IPI25120001"
• "Total sales this month"
• "Orders grouped by status"

Type *help* for more examples."""
    
    def _get_greeting(self) -> str:
        """Return greeting message."""
        today = datetime.now().strftime('%Y-%m-%d')
        collections = ", ".join(self.schema.collection_list[:5])
        return f"""Hello! 👋 I'm your *MongoDB Assistant*.

📅 Today: {today}
📦 Collections: {collections}

*Example queries:*
• "Show all sales orders"
• "Highest sales in last 7 days"
• "For invoice IPI25120001, show total by product"
• "Orders grouped by status"

What would you like to know?"""