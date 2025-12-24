"""
Date Utilities Module
=====================

This module handles date extraction and calculation from natural language queries.

Features:
- Detect date-related phrases (last 7 days, this month, yesterday, etc.)
- Calculate actual date ranges
- Provide date context for LLM prompts

Usage:
    from utils.date_utils import DateExtractor
    
    extractor = DateExtractor()
    date_context = extractor.extract_date_context("sales in last 7 days")
    print(date_context)
    # {'has_date_reference': True, 'start_date': '2024-12-17', 'end_date': '2024-12-24', ...}
"""

import re
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple

from utils.logger import get_logger

logger = get_logger(__name__)


class DateExtractor:
    """
    Extracts and calculates date ranges from natural language queries.
    
    Supported phrases:
    - "last N days/weeks/months"
    - "past N days/weeks/months"
    - "this week/month/year"
    - "today", "yesterday"
    - "since <date>"
    - Specific dates (YYYY-MM-DD, DD/MM/YYYY, etc.)
    
    Example:
        >>> extractor = DateExtractor()
        >>> context = extractor.extract_date_context("orders from last 7 days")
        >>> print(context['start_date'])
        '2024-12-17'
    """
    
    def __init__(self):
        """Initialize date extractor with current date."""
        self.today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    
    def refresh_today(self):
        """Refresh today's date (call at start of each query)."""
        self.today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    
    def extract_date_context(self, query: str) -> Dict[str, Any]:
        """
        Extract date context from a natural language query.
        
        Args:
            query: User's natural language query
        
        Returns:
            Dict containing:
                - has_date_reference: bool - whether query has date terms
                - original_phrase: str - the matched date phrase
                - start_date: str - ISO format start date
                - end_date: str - ISO format end date
                - start_datetime: datetime - start as datetime object
                - end_datetime: datetime - end as datetime object
                - date_field_hint: str - suggested MongoDB date field
                - mongo_query: dict - ready-to-use MongoDB date filter
        
        Example:
            >>> ctx = extractor.extract_date_context("sales in last 7 days")
            >>> print(ctx['mongo_query'])
            {'$gte': datetime(...), '$lte': datetime(...)}
        """
        self.refresh_today()
        query_lower = query.lower()
        
        # Default result (no date reference)
        result = {
            'has_date_reference': False,
            'original_phrase': None,
            'start_date': None,
            'end_date': None,
            'start_datetime': None,
            'end_datetime': None,
            'date_field_hint': None,
            'mongo_query': None,
            'current_date': self.today.strftime('%Y-%m-%d'),
            'current_datetime': self.today
        }
        
        # Try to match date patterns
        date_range = None
        matched_phrase = None
        
        # Pattern 1: "last/past N days/weeks/months/years"
        pattern1 = r'(last|past)\s+(\d+)\s+(day|days|week|weeks|month|months|year|years)'
        match1 = re.search(pattern1, query_lower)
        if match1:
            matched_phrase = match1.group(0)
            number = int(match1.group(2))
            unit = match1.group(3).rstrip('s')  # Remove 's' to normalize
            date_range = self._calculate_range_from_unit(number, unit)
        
        # Pattern 2: "this week/month/year"
        if not date_range:
            pattern2 = r'this\s+(week|month|year)'
            match2 = re.search(pattern2, query_lower)
            if match2:
                matched_phrase = match2.group(0)
                unit = match2.group(1)
                date_range = self._calculate_this_period(unit)
        
        # Pattern 3: "today"
        if not date_range and 'today' in query_lower:
            matched_phrase = 'today'
            date_range = (self.today, self.today.replace(hour=23, minute=59, second=59))
        
        # Pattern 4: "yesterday"
        if not date_range and 'yesterday' in query_lower:
            matched_phrase = 'yesterday'
            yesterday = self.today - timedelta(days=1)
            date_range = (yesterday, yesterday.replace(hour=23, minute=59, second=59))
        
        # Pattern 5: "last week" (without number)
        if not date_range and re.search(r'last\s+week(?!\s*\d)', query_lower):
            matched_phrase = 'last week'
            date_range = self._calculate_range_from_unit(1, 'week')
        
        # Pattern 6: "last month" (without number)
        if not date_range and re.search(r'last\s+month(?!\s*\d)', query_lower):
            matched_phrase = 'last month'
            date_range = self._calculate_range_from_unit(1, 'month')
        
        # Pattern 7: "recent" or "recently" (default to last 7 days)
        if not date_range and re.search(r'recent(?:ly)?', query_lower):
            matched_phrase = 'recent'
            date_range = self._calculate_range_from_unit(7, 'day')
        
        # Pattern 8: Specific date formats (YYYY-MM-DD)
        if not date_range:
            pattern_iso = r'(\d{4}-\d{2}-\d{2})'
            match_iso = re.search(pattern_iso, query)
            if match_iso:
                try:
                    specific_date = datetime.strptime(match_iso.group(1), '%Y-%m-%d')
                    matched_phrase = match_iso.group(1)
                    date_range = (specific_date, specific_date.replace(hour=23, minute=59, second=59))
                except ValueError:
                    pass
        
        # If we found a date range, populate the result
        if date_range:
            start_dt, end_dt = date_range
            result.update({
                'has_date_reference': True,
                'original_phrase': matched_phrase,
                'start_date': start_dt.strftime('%Y-%m-%d'),
                'end_date': end_dt.strftime('%Y-%m-%d'),
                'start_datetime': start_dt,
                'end_datetime': end_dt,
                'date_field_hint': self._guess_date_field(query_lower),
                'mongo_query': {
                    '$gte': start_dt,
                    '$lte': end_dt
                }
            })
            
            logger.info(f"📅 Extracted date: {matched_phrase} -> {result['start_date']} to {result['end_date']}")
        
        return result
    
    def _calculate_range_from_unit(self, number: int, unit: str) -> Tuple[datetime, datetime]:
        """
        Calculate date range based on number and unit.
        
        Args:
            number: Number of units (e.g., 7)
            unit: Time unit (day, week, month, year)
        
        Returns:
            Tuple of (start_datetime, end_datetime)
        """
        end_dt = self.today.replace(hour=23, minute=59, second=59)
        
        if unit == 'day':
            start_dt = self.today - timedelta(days=number)
        elif unit == 'week':
            start_dt = self.today - timedelta(weeks=number)
        elif unit == 'month':
            # Approximate months as 30 days
            start_dt = self.today - timedelta(days=number * 30)
        elif unit == 'year':
            start_dt = self.today - timedelta(days=number * 365)
        else:
            start_dt = self.today - timedelta(days=number)
        
        return (start_dt, end_dt)
    
    def _calculate_this_period(self, unit: str) -> Tuple[datetime, datetime]:
        """
        Calculate date range for 'this week/month/year'.
        
        Args:
            unit: Period unit (week, month, year)
        
        Returns:
            Tuple of (start_datetime, end_datetime)
        """
        end_dt = self.today.replace(hour=23, minute=59, second=59)
        
        if unit == 'week':
            # Start of this week (Monday)
            start_dt = self.today - timedelta(days=self.today.weekday())
        elif unit == 'month':
            # Start of this month
            start_dt = self.today.replace(day=1)
        elif unit == 'year':
            # Start of this year
            start_dt = self.today.replace(month=1, day=1)
        else:
            start_dt = self.today
        
        return (start_dt, end_dt)
    
    def _guess_date_field(self, query_lower: str) -> str:
        """
        Guess the MongoDB date field based on query context.
        
        Args:
            query_lower: Lowercase query string
        
        Returns:
            Suggested field name for date filtering
        """
        # Map keywords to likely date fields
        field_hints = {
            'order': 'orderDate',
            'sale': 'orderDate',
            'invoice': 'invoiceDate',
            'delivery': 'deliveryDate',
            'purchase': 'purchaseDate',
            'created': 'createdAt',
            'updated': 'updatedAt',
            'payment': 'paymentDate',
        }
        
        for keyword, field in field_hints.items():
            if keyword in query_lower:
                return field
        
        # Default fallback
        return 'createdAt'
    
    def get_date_prompt_context(self, query: str) -> str:
        """
        Generate a context string to inject into LLM prompt.
        
        This gives the LLM awareness of current date and calculated ranges.
        
        Args:
            query: User's query
        
        Returns:
            String to append to system prompt
        
        Example:
            >>> context = extractor.get_date_prompt_context("sales last 7 days")
            >>> print(context)
            '## CURRENT DATE CONTEXT
             Today is: 2024-12-24
             User mentioned "last 7 days"
             Date range: 2024-12-17 to 2024-12-24
             Use this filter: {"orderDate": {"$gte": ISODate("2024-12-17"), ...}}'
        """
        self.refresh_today()
        date_ctx = self.extract_date_context(query)
        
        # Always include current date
        context_lines = [
            "\n## CURRENT DATE CONTEXT",
            f"Today's date is: {self.today.strftime('%Y-%m-%d')} ({self.today.strftime('%A, %B %d, %Y')})"
        ]
        
        if date_ctx['has_date_reference']:
            context_lines.extend([
                f"\nUser mentioned: \"{date_ctx['original_phrase']}\"",
                f"Calculated date range: {date_ctx['start_date']} to {date_ctx['end_date']}",
                f"Suggested date field: {date_ctx['date_field_hint']}",
                "",
                "USE THIS DATE FILTER IN YOUR QUERY:",
                f'{{"${date_ctx["date_field_hint"]}": {{"$gte": ISODate("{date_ctx["start_date"]}T00:00:00Z"), "$lte": ISODate("{date_ctx["end_date"]}T23:59:59Z")}}}}',
                "",
                "IMPORTANT: Convert the ISODate to proper MongoDB format in your pipeline.",
                "Example $match stage:",
                f'{{"$match": {{"{date_ctx["date_field_hint"]}": {{"$gte": ISODate("{date_ctx["start_date"]}T00:00:00Z"), "$lte": ISODate("{date_ctx["end_date"]}T23:59:59Z")}}}}}}'
            ])
        else:
            context_lines.append("\nNo specific date range detected in query.")
        
        return "\n".join(context_lines)


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_date_extractor: Optional[DateExtractor] = None


def get_date_extractor() -> DateExtractor:
    """
    Get singleton DateExtractor instance.
    
    Returns:
        DateExtractor: Shared instance
    """
    global _date_extractor
    if _date_extractor is None:
        _date_extractor = DateExtractor()
    return _date_extractor


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def extract_dates_from_query(query: str) -> Dict[str, Any]:
    """
    Convenience function to extract dates from query.
    
    Args:
        query: User query string
    
    Returns:
        Date context dictionary
    """
    return get_date_extractor().extract_date_context(query)


def get_date_context_for_prompt(query: str) -> str:
    """
    Convenience function to get date context for LLM prompt.
    
    Args:
        query: User query string
    
    Returns:
        Context string for prompt
    """
    return get_date_extractor().get_date_prompt_context(query)