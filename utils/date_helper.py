"""
Date Helper Module
==================

Extracts and calculates date ranges from natural language queries.
  
Supported patterns:
- "last N days/weeks/months"
- "this week/month"
- "today", "yesterday"
- "last Monday", "last Tuesday", etc.
- "between Monday and Friday"
- "from Monday to today"
- "recent"

Usage:
    from utils.date_helper import DateHelper
    
    date_info = DateHelper.extract_date_range("sales from last Monday")
    print(date_info['start_date'])  # datetime object
"""

import re
from datetime import datetime, timedelta
from typing import Dict, Any

from utils.logger import get_logger

logger = get_logger(__name__)


class DateHelper:
    """Extract and calculate dates from natural language."""
    
    # Day name to weekday number (Monday=0, Sunday=6)
    DAY_NAMES = {
        'monday': 0, 'mon': 0,
        'tuesday': 1, 'tue': 1, 'tues': 1,
        'wednesday': 2, 'wed': 2,
        'thursday': 3, 'thu': 3, 'thur': 3, 'thurs': 3,
        'friday': 4, 'fri': 4,
        'saturday': 5, 'sat': 5,
        'sunday': 6, 'sun': 6
    }
    
    @staticmethod
    def extract_date_range(query: str) -> Dict[str, Any]:
        """
        Extract date range from query like 'last 7 days', 'last Monday', etc.
        
        Args:
            query: Natural language query string
        
        Returns:
            Dict containing:
                - has_date: bool - whether date was detected
                - start_date: datetime - start of range
                - end_date: datetime - end of range
                - phrase: str - matched phrase
        """
        query_lower = query.lower().strip()
        today = datetime.now().replace(hour=23, minute=59, second=59, microsecond=999999)
        today_start = today.replace(hour=0, minute=0, second=0, microsecond=0)
        
        result = {
            'has_date': False,
            'start_date': None,
            'end_date': None,
            'phrase': None
        }
        
        # =================================================================
        # Pattern: "between [day] and [day]" or "from [day] to [day]"
        # =================================================================
        between_pattern = r'(?:between|from)\s+(?:last\s+)?(\w+)\s+(?:and|to)\s+(?:last\s+)?(\w+)'
        match = re.search(between_pattern, query_lower)
        if match:
            start_day_name = match.group(1)
            end_day_name = match.group(2)
            
            start_date = DateHelper._get_day_date(start_day_name, today_start)
            end_date = DateHelper._get_day_date(end_day_name, today_start)
            
            if start_date and end_date:
                # If end is "today", use today
                if end_day_name == 'today':
                    end_date = today
                else:
                    end_date = end_date.replace(hour=23, minute=59, second=59)
                
                # If start is after end, start was from previous week
                if start_date > end_date:
                    start_date = start_date - timedelta(days=7)
                
                result['start_date'] = start_date
                result['end_date'] = end_date
                result['has_date'] = True
                result['phrase'] = f"from {start_day_name} to {end_day_name}"
                logger.info(f"📅 Detected: {result['phrase']} -> {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}")
                return result
        
        # =================================================================
        # Pattern: "last [day_name]" - e.g., "last Monday"
        # =================================================================
        last_day_pattern = r'last\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)'
        match = re.search(last_day_pattern, query_lower)
        if match:
            day_name = match.group(1)
            day_date = DateHelper._get_last_day(day_name, today_start)
            
            if day_date:
                result['start_date'] = day_date
                result['end_date'] = today
                result['has_date'] = True
                result['phrase'] = f"last {day_name} to today"
                logger.info(f"📅 Detected: {result['phrase']} -> {day_date.strftime('%Y-%m-%d')} to {today.strftime('%Y-%m-%d')}")
                return result
        
        # =================================================================
        # Pattern: "since [day_name]" - e.g., "since Monday"
        # =================================================================
        since_day_pattern = r'since\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)'
        match = re.search(since_day_pattern, query_lower)
        if match:
            day_name = match.group(1)
            day_date = DateHelper._get_last_day(day_name, today_start)
            
            if day_date:
                result['start_date'] = day_date
                result['end_date'] = today
                result['has_date'] = True
                result['phrase'] = f"since {day_name}"
                logger.info(f"📅 Detected: {result['phrase']}")
                return result
        
        # =================================================================
        # Pattern: "last N days"
        # =================================================================
        match = re.search(r'last\s+(\d+)\s+days?', query_lower)
        if match:
            days = int(match.group(1))
            result['start_date'] = (today_start - timedelta(days=days))
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = f"last {days} days"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "last N weeks"
        # =================================================================
        match = re.search(r'last\s+(\d+)\s+weeks?', query_lower)
        if match:
            weeks = int(match.group(1))
            result['start_date'] = (today_start - timedelta(weeks=weeks))
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = f"last {weeks} weeks"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "last N months"
        # =================================================================
        match = re.search(r'last\s+(\d+)\s+months?', query_lower)
        if match:
            months = int(match.group(1))
            result['start_date'] = (today_start - timedelta(days=months * 30))
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = f"last {months} months"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "last week" (no number)
        # =================================================================
        if re.search(r'last\s+week(?!\s*day)', query_lower):
            result['start_date'] = (today_start - timedelta(weeks=1))
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "last week"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "last month" (no number)
        # =================================================================
        if re.search(r'last\s+month', query_lower):
            result['start_date'] = (today_start - timedelta(days=30))
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "last month"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "this week"
        # =================================================================
        if 'this week' in query_lower:
            start_of_week = today_start - timedelta(days=today_start.weekday())
            result['start_date'] = start_of_week
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "this week"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "this month"
        # =================================================================
        if 'this month' in query_lower:
            result['start_date'] = today_start.replace(day=1)
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "this month"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "today"
        # =================================================================
        if 'today' in query_lower:
            result['start_date'] = today_start
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "today"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "yesterday"
        # =================================================================
        if 'yesterday' in query_lower:
            yesterday = today_start - timedelta(days=1)
            result['start_date'] = yesterday
            result['end_date'] = yesterday.replace(hour=23, minute=59, second=59, microsecond=999999)
            result['has_date'] = True
            result['phrase'] = "yesterday"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: "recent" (default to last 7 days)
        # =================================================================
        if 'recent' in query_lower:
            result['start_date'] = (today_start - timedelta(days=7))
            result['end_date'] = today
            result['has_date'] = True
            result['phrase'] = "recent (last 7 days)"
            logger.info(f"📅 Detected: {result['phrase']}")
            return result
        
        # =================================================================
        # Pattern: Specific date "YYYY-MM-DD"
        # =================================================================
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', query_lower)
        if date_match:
            try:
                specific_date = datetime.strptime(date_match.group(1), '%Y-%m-%d')
                result['start_date'] = specific_date
                result['end_date'] = specific_date.replace(hour=23, minute=59, second=59)
                result['has_date'] = True
                result['phrase'] = date_match.group(1)
                logger.info(f"📅 Detected: {result['phrase']}")
                return result
            except ValueError:
                pass
        
        # =================================================================
        # Pattern: "on [day_name]" - e.g., "on Monday"
        # =================================================================
        on_day_pattern = r'on\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)'
        match = re.search(on_day_pattern, query_lower)
        if match:
            day_name = match.group(1)
            day_date = DateHelper._get_last_day(day_name, today_start)
            
            if day_date:
                result['start_date'] = day_date
                result['end_date'] = day_date.replace(hour=23, minute=59, second=59)
                result['has_date'] = True
                result['phrase'] = f"on {day_name}"
                logger.info(f"📅 Detected: {result['phrase']}")
                return result
        
        return result
    
    @staticmethod
    def _get_last_day(day_name: str, reference_date: datetime) -> datetime:
        """
        Get the date of the last occurrence of a day name.
        
        Args:
            day_name: Name of day (monday, tue, etc.)
            reference_date: Reference date (usually today)
        
        Returns:
            datetime of that day
        """
        day_name_lower = day_name.lower()
        
        if day_name_lower not in DateHelper.DAY_NAMES:
            return None
        
        target_weekday = DateHelper.DAY_NAMES[day_name_lower]
        current_weekday = reference_date.weekday()
        
        # Calculate days to go back
        days_back = current_weekday - target_weekday
        if days_back <= 0:
            days_back += 7  # Go to previous week
        
        return reference_date - timedelta(days=days_back)
    
    @staticmethod
    def _get_day_date(day_name: str, reference_date: datetime) -> datetime:
        """
        Get date for a day name. Handles 'today', 'yesterday', and day names.
        
        Args:
            day_name: Day name or 'today'/'yesterday'
            reference_date: Reference date
        
        Returns:
            datetime for that day
        """
        day_name_lower = day_name.lower()
        
        if day_name_lower == 'today':
            return reference_date
        
        if day_name_lower == 'yesterday':
            return reference_date - timedelta(days=1)
        
        return DateHelper._get_last_day(day_name, reference_date)
    
    @staticmethod
    def get_date_field(query: str) -> str:
        """
        Determine which date field to use based on query context.
        
        Args:
            query: Natural language query
        
        Returns:
            str: Field name (orderDate, invoiceDate, etc.)
        """
        query_lower = query.lower()
        if 'invoice' in query_lower:
            return 'invoiceDate'
        if 'delivery' in query_lower:
            return 'deliveryDate'
        if 'purchase' in query_lower:
            return 'purchaseDate'
        return 'orderDate'  # Default
    
    @staticmethod
    def format_date_range(date_info: Dict[str, Any]) -> str:
        """
        Format date range for display.
        
        Args:
            date_info: Date info dict from extract_date_range
        
        Returns:
            str: Formatted date range string
        """
        if not date_info.get('has_date'):
            return ""
        
        start = date_info['start_date'].strftime('%Y-%m-%d')
        end = date_info['end_date'].strftime('%Y-%m-%d')
        return f"{start} to {end}"