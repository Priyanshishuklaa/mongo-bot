"""
Message Queue Service
=====================

Ensures messages from the same user are processed sequentially.
Prevents race conditions and out-of-order responses.

Features:
- Per-user message queuing
- Sequential processing
- Timeout handling
- Queue status tracking

Usage:
    from services.message_queue import get_message_queue
    
    queue = get_message_queue()
    queue.enqueue(phone_number, message, callback_fn)
"""

import threading
import queue
import time
from typing import Callable, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict

from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class QueuedMessage:
    """Represents a message in the queue."""
    phone_number: str
    message: str
    message_id: str
    callback: Callable[[str, str], None]  # (phone_number, response) -> None
    enqueued_at: datetime = field(default_factory=datetime.now)
    
    def age_seconds(self) -> float:
        """Get age of message in seconds."""
        return (datetime.now() - self.enqueued_at).total_seconds()


class UserMessageQueue:
    """
    Per-user message queue with sequential processing.
    
    Each user has their own queue, and messages are processed
    one at a time in order. This prevents:
    - Race conditions
    - Out-of-order responses
    - Duplicate processing
    """
    
    def __init__(
        self,
        max_queue_size: int = 10,
        message_timeout: float = 120.0,
        max_workers: int = 10
    ):
        """
        Initialize message queue.
        
        Args:
            max_queue_size: Max messages per user queue
            message_timeout: Timeout for processing a message
            max_workers: Max concurrent user processors
        """
        self.max_queue_size = max_queue_size
        self.message_timeout = message_timeout
        self.max_workers = max_workers
        
        # Per-user queues
        self._queues: Dict[str, queue.Queue] = defaultdict(lambda: queue.Queue(maxsize=max_queue_size))
        
        # Track which users are being processed
        self._processing: Dict[str, bool] = {}
        self._processing_lock = threading.Lock()
        
        # Worker thread pool
        self._executor_lock = threading.Lock()
        self._active_workers = 0
        
        # Statistics
        self.stats = {
            "total_enqueued": 0,
            "total_processed": 0,
            "total_dropped": 0,
            "total_timeouts": 0,
            "total_errors": 0
        }
        
        # Processed message IDs (for deduplication)
        self._processed_ids: set = set()
        self._processed_lock = threading.Lock()
        
        logger.info(f"✅ Message queue initialized (max_queue={max_queue_size}, timeout={message_timeout}s)")
    
    def enqueue(
        self,
        phone_number: str,
        message: str,
        message_id: str,
        callback: Callable[[str, str], None]
    ) -> bool:
        """
        Add a message to the user's queue.
        
        Args:
            phone_number: User's phone number
            message: Message text
            message_id: Unique message ID
            callback: Function to call with response (phone, response)
        
        Returns:
            True if enqueued, False if dropped (queue full or duplicate)
        """
        # Check for duplicate
        with self._processed_lock:
            if message_id in self._processed_ids:
                logger.debug(f"⏭️ Duplicate message ignored: {message_id}")
                return False
            self._processed_ids.add(message_id)
            
            # Cleanup old IDs if too many
            if len(self._processed_ids) > 10000:
                self._processed_ids = set(list(self._processed_ids)[-5000:])
        
        # Create queued message
        queued_msg = QueuedMessage(
            phone_number=phone_number,
            message=message,
            message_id=message_id,
            callback=callback
        )
        
        # Get user's queue
        user_queue = self._queues[phone_number]
        
        # Try to add to queue
        try:
            user_queue.put_nowait(queued_msg)
            self.stats["total_enqueued"] += 1
            
            queue_size = user_queue.qsize()
            logger.info(f"📥 Queued message for {phone_number} (queue size: {queue_size})")
            
            # Start processor if not already running
            self._ensure_processor_running(phone_number)
            
            return True
            
        except queue.Full:
            logger.warning(f"⚠️ Queue full for {phone_number}, dropping message")
            self.stats["total_dropped"] += 1
            
            # Send "busy" response
            try:
                callback(phone_number, self._get_busy_message(user_queue.qsize()))
            except:
                pass
            
            return False
    
    def _ensure_processor_running(self, phone_number: str):
        """Ensure a processor is running for this user."""
        with self._processing_lock:
            if self._processing.get(phone_number, False):
                # Already processing this user
                return
            
            if self._active_workers >= self.max_workers:
                # Too many workers, will be picked up later
                logger.debug(f"Max workers reached, {phone_number} will wait")
                return
            
            # Mark as processing and start worker
            self._processing[phone_number] = True
            self._active_workers += 1
        
        # Start processor thread
        thread = threading.Thread(
            target=self._process_user_queue,
            args=(phone_number,),
            daemon=True
        )
        thread.start()
    
    def _process_user_queue(self, phone_number: str):
        """Process all messages in a user's queue sequentially."""
        logger.info(f"🔄 Starting queue processor for {phone_number}")
        
        try:
            user_queue = self._queues[phone_number]
            
            while True:
                try:
                    # Get next message (with timeout)
                    queued_msg = user_queue.get(timeout=1.0)
                    
                    # Check if message is too old
                    if queued_msg.age_seconds() > self.message_timeout:
                        logger.warning(f"⏰ Message timeout for {phone_number}: {queued_msg.message[:30]}...")
                        self.stats["total_timeouts"] += 1
                        user_queue.task_done()
                        continue
                    
                    # Process the message
                    logger.info(f"⚙️ Processing for {phone_number}: {queued_msg.message[:50]}...")
                    
                    try:
                        # Call the callback (this does the actual processing)
                        queued_msg.callback(phone_number, queued_msg.message)
                        self.stats["total_processed"] += 1
                        
                    except Exception as e:
                        logger.error(f"❌ Error processing message: {e}")
                        self.stats["total_errors"] += 1
                    
                    user_queue.task_done()
                    
                except queue.Empty:
                    # No more messages, check if we should exit
                    if user_queue.empty():
                        break
                    continue
        
        finally:
            # Cleanup
            with self._processing_lock:
                self._processing[phone_number] = False
                self._active_workers -= 1
            
            logger.info(f"✅ Queue processor finished for {phone_number}")
    
    def _get_busy_message(self, queue_size: int) -> str:
        """Get busy message when queue is full."""
        return f"""⏳ *Please Wait*

I'm currently processing your previous messages.
You have {queue_size} message(s) in queue.

Please wait for responses before sending more."""
    
    def get_queue_status(self, phone_number: str = None) -> Dict[str, Any]:
        """Get queue status for a user or all users."""
        if phone_number:
            user_queue = self._queues.get(phone_number)
            return {
                "phone_number": phone_number,
                "queue_size": user_queue.qsize() if user_queue else 0,
                "is_processing": self._processing.get(phone_number, False)
            }
        
        # All users
        return {
            "active_workers": self._active_workers,
            "max_workers": self.max_workers,
            "users_with_queues": len(self._queues),
            "users_processing": sum(1 for v in self._processing.values() if v),
            "stats": self.stats.copy()
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """Get queue statistics."""
        return {
            **self.stats,
            "active_workers": self._active_workers,
            "users_in_queue": len([q for q in self._queues.values() if not q.empty()])
        }
    
    def clear_user_queue(self, phone_number: str) -> int:
        """Clear all pending messages for a user."""
        user_queue = self._queues.get(phone_number)
        if not user_queue:
            return 0
        
        cleared = 0
        while not user_queue.empty():
            try:
                user_queue.get_nowait()
                cleared += 1
            except queue.Empty:
                break
        
        logger.info(f"🗑️ Cleared {cleared} messages for {phone_number}")
        return cleared


# =============================================================================
# SINGLETON
# =============================================================================

_message_queue: Optional[UserMessageQueue] = None
_lock = threading.Lock()


def get_message_queue() -> UserMessageQueue:
    """Get singleton message queue instance."""
    global _message_queue
    
    if _message_queue is None:
        with _lock:
            if _message_queue is None:
                _message_queue = UserMessageQueue()
    
    return _message_queue


def reset_message_queue():
    """Reset message queue (for testing)."""
    global _message_queue
    _message_queue = None