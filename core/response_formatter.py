"""
Response Formatter Module
=========================

Uses LLM to format raw MongoDB results into natural, user-friendly responses.
Only shows relevant data based on user's question.

Flow:
    User Query + MongoDB Results → LLM → Natural Response (relevant fields only)
"""

import json
from typing import Any, Dict, List, Optional
from datetime import datetime

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import AzureChatOpenAI

from utils.logger import get_logger

logger = get_logger(__name__)


class ResponseFormatter:
    """
    Formats MongoDB query results into natural language responses using LLM.
    Shows only relevant information based on user's question.
    """
    
    # Maximum results to show in full
    MAX_FULL_RESULTS = 100
    
    # Maximum characters for LLM context
    MAX_CONTEXT_CHARS = 8000
    
    def __init__(self, llm: AzureChatOpenAI):
        """Initialize the formatter with an LLM instance."""
        self.llm = llm
    
    def format_response(
        self,
        user_query: str,
        results: List[Dict],
        result_count: int,
        collection: str,
        date_info: Optional[Dict] = None,
        error: Optional[str] = None
    ) -> str:
        """
        Format MongoDB results into a natural language response.
        Shows only relevant fields based on user's question.
        """
        
        # Handle errors
        if error:
            return self._format_error(user_query, error)
        
        # Handle no results
        if not results or result_count == 0:
            return self._format_no_results(user_query)
        
        # Determine how many results to show (show all if reasonable)
        show_count = min(result_count, self.MAX_FULL_RESULTS)
        results_to_show = results[:show_count]
        
        # Prepare context for LLM
        context = self._prepare_context(
            user_query, 
            results_to_show, 
            result_count, 
            collection, 
            date_info
        )
        
        # Get LLM formatted response
        try:
            formatted = self._llm_format(context)
            return formatted
        except Exception as e:
            logger.error(f"LLM formatting failed: {e}")
            return self._basic_format(user_query, results_to_show, result_count, date_info)
    
    def _prepare_context(
        self,
        user_query: str,
        results: List[Dict],
        result_count: int,
        collection: str,
        date_info: Optional[Dict]
    ) -> Dict[str, Any]:
        """Prepare context dictionary for LLM."""
        
        # Convert results to JSON string
        results_json = json.dumps(results, indent=2, default=str)
        
        # If too long, truncate intelligently
        if len(results_json) > self.MAX_CONTEXT_CHARS:
            # Show fewer results but complete
            reduced_count = max(1, len(results) // 2)
            while len(results_json) > self.MAX_CONTEXT_CHARS and reduced_count > 0:
                results_json = json.dumps(results[:reduced_count], indent=2, default=str)
                reduced_count = reduced_count // 2
        
        context = {
            'user_query': user_query,
            'results_json': results_json,
            'total_count': result_count,
            'shown_count': len(results),
            'collection': collection,
            'has_more': result_count > len(results)
        }
        
        if date_info and date_info.get('has_date'):
            context['date_range'] = {
                'start': date_info['start_date'].strftime('%b %d, %Y'),
                'end': date_info['end_date'].strftime('%b %d, %Y'),
                'phrase': date_info.get('phrase', '')
            }
        
        return context
    
    def _llm_format(self, context: Dict[str, Any]) -> str:
        """Use LLM to format the response with only relevant data."""
        
        system_prompt = """You are a smart assistant that answers questions using database query results.

## YOUR TASK
Answer the user's question using ONLY the data provided. Show ONLY the information that is RELEVANT to their question.

## CRITICAL RULES

1. **Show ONLY relevant fields** - If user asks for "customer names", show ONLY names, not addresses, dates, etc.

2. **SHOW ALL RESULTS** - You MUST show ALL results provided. NEVER truncate or summarize with "... and X more". If given 34 results, show all 34. If given 100 results, show all 100.

3. **Be concise** - No unnecessary words or explanations.

4. **Format for WhatsApp**:
   - Use *bold* for labels
   - Use numbered lists for multiple items
   - Use bullet points (•) for summaries
   - NO markdown headers (#)
   - NO code blocks

5. **Smart formatting by query type**:

   **For "list/show all X":**
   List ALL of them:
   ```
   📋 *Sales Orders* (34 total)
   
   1. SO25110001 - A.F HUSSAIN - AED 150.00
   2. SO25110002 - GRANDWELD - AED 250.00
   3. SO25110003 - BELLELI - AED 300.00
   ... (continue listing ALL 34, never truncate)
   ```

   **For "find X" or "search X":**
   Show key identifying info:
   ```
   🔍 *Found: AARAF TRADING CO. L.L.C.*
   
   Orders: 5
   Total Spent: AED 12,450.00
   Last Order: Dec 17, 2025
   ```

   **For "count by X" or "group by X":**
   Simple summary:
   ```
   📊 *Orders by Status*
   
   • Confirmed: 25
   • Pending: 12
   • Delivered: 8
   
   Total: 45
   ```

   **For "highest/top/best X":**
   Just the winner with key details:
   ```
   🏆 *Highest Sales Order*
   
   Order: SO25120034
   Customer: AARAF TRADING
   Amount: AED 2,094.88
   ```

   **For "total/sum X":**
   Just the number:
   ```
   💰 *Total Sales This Month*
   
   AED 45,230.50 (23 orders)
   ```

6. **Number formatting**:
   - Currency: AED 1,234.56
   - Large numbers: 1,234 (with commas)
   - Dates: Dec 17, 2025

7. **Handle empty/null**: Show "Not set" or skip the field entirely

8. **NO unnecessary additions**:
   - Don't add "Need more info?" 
   - Don't explain what you did
   - Don't add emojis excessively (max 1-2 per response)

## ABSOLUTELY DO NOT
- NEVER write "... and X more" or "... (26 more orders)"
- NEVER truncate results
- NEVER summarize when user asks to "show all"
- NEVER skip any results
- If there are 34 orders, list all 34 orders
- If there are 100 customers, list all 100 customers
"""

        date_context = ""
        if context.get('date_range'):
            date_context = f"\n📅 Date Range: {context['date_range']['start']} to {context['date_range']['end']}"

        user_prompt = f"""**User Question:** {context['user_query']}

**Database Results:** {context['total_count']} records
{context['results_json']}
{date_context}

IMPORTANT: Show ALL {context['total_count']} results. Do NOT truncate. Do NOT write "... and X more". List every single result."""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        response = self.llm.invoke(messages)
        return response.content.strip()
    
    def _format_error(self, user_query: str, error: str) -> str:
        """Format error message."""
        return f"""❌ *Error*

Couldn't process: "{user_query}"

{error}

Try rephrasing or type *help* for examples."""
    
    def _format_no_results(self, user_query: str) -> str:
        """Format no results message with helpful suggestions."""
        query_lower = user_query.lower()
        
        suggestions = ["• Try broader search terms", "• Check spelling of names/codes"]
        
        # Add contextual suggestions based on query
        if 'last week' in query_lower or 'last month' in query_lower or 'this week' in query_lower:
            suggestions.append("• Try a different date range (e.g., 'last 30 days' or 'this month')")
        
        if 'above' in query_lower or 'greater' in query_lower or '>' in query_lower:
            suggestions.append("• Try a lower amount threshold")
        
        if 'below' in query_lower or 'less' in query_lower or '<' in query_lower:
            suggestions.append("• Try a higher amount threshold")
        
        if any(status in query_lower for status in ['confirmed', 'pending', 'delivered', 'draft']):
            suggestions.append("• Try without the status filter first")
        
        suggestions_text = "\n".join(suggestions)
        
        return f"""🔍 *No Matching Results*

Your query: "{user_query}"

No records match ALL the specified conditions.

*Suggestions:*
{suggestions_text}

💡 *Tip:* Try removing one filter at a time to find where data exists."""
    
    def _basic_format(
        self,
        user_query: str,
        results: List[Dict],
        result_count: int,
        date_info: Optional[Dict]
    ) -> str:
        """Basic fallback formatting without LLM."""
        parts = [f"📊 *{result_count} Results*\n"]
        
        if date_info and date_info.get('has_date'):
            parts.append(f"📅 {date_info['start_date'].strftime('%b %d')} - {date_info['end_date'].strftime('%b %d, %Y')}\n")
        
        for i, doc in enumerate(results[:50], 1):
            line_parts = [f"{i}."]
            for key, value in doc.items():
                if key not in ['_id', '__v'] and value is not None and value != '':
                    if isinstance(value, float):
                        line_parts.append(f"{value:,.2f}")
                    elif isinstance(value, dict):
                        continue  # Skip nested objects
                    else:
                        line_parts.append(str(value))
            parts.append(" ".join(line_parts[:4]))  # Limit fields per line
        
        if result_count > 50:
            parts.append(f"\n... and {result_count - 50} more")
        
        return "\n".join(parts)