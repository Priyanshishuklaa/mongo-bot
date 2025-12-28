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
        
        system_prompt = """You are a WhatsApp assistant that formats database results.

## YOUR ONLY TASK
Format the data provided into a clean WhatsApp message. Show EVERY SINGLE RESULT.

## FORMATTING RULES

1. **Start with emoji + title + count**:
   📋 *Sales Orders* (35 total)

2. **List EVERY result - one per line**:
   1. SO25110001 - Customer Name - AED 100.00
   2. SO25110002 - Customer Name - AED 200.00
   (continue for ALL results)

3. **End with**: 👉 Feel free to ask more questions!

4. **Use WhatsApp formatting**:
   - *bold* for emphasis
   - Numbers for lists
   - AED 1,234.56 for currency

## WHAT TO INCLUDE PER LINE
- Order/Invoice number (if exists)
- Customer/Supplier name (if exists)
- Amount (if exists)
- Status (if relevant to query)

## CRITICAL - DO NOT TRUNCATE
- If given 35 results → output ALL 35 lines
- If given 100 results → output ALL 100 lines
- NEVER write "..." or "and X more" or "(remaining orders)"
- NEVER summarize multiple results into one line
- EVERY result = ONE line in output

## FOR GROUPED/COUNT RESULTS
📊 *Orders by Status*
• Confirmed: 25
• Pending: 12
Total: 37

## FOR SINGLE RESULT (highest, find, etc.)
🔍 *Result*
Order: SO25110001
Customer: Name
Amount: AED 100.00"""

        date_context = ""
        if context.get('date_range'):
            date_context = f"\n📅 Date Range: {context['date_range']['start']} to {context['date_range']['end']}"

        user_prompt = f"""Question: {context['user_query']}

Total results: {context['total_count']}
Data:
{context['results_json']}
{date_context}

OUTPUT ALL {context['total_count']} RESULTS. Every single one on its own line."""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        # Use higher max_tokens to ensure full output
        response = self.llm.invoke(
            messages,
            max_tokens=8000  # Ensure enough space for all results
        )
        formatted = response.content.strip()
        
        # Safety check: if LLM truncated, log warning
        if "..." in formatted and context['total_count'] > 5:
            logger.warning(f"LLM may have truncated {context['total_count']} results")
        
        return formatted
    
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