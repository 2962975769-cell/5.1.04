from typing import Dict, List, Any, Callable, Optional
from dataclasses import dataclass, field
import threading
import logging
from .events import Event, EventType

logger = logging.getLogger(__name__)

EventHandler = Callable[[Event], None]


@dataclass
class Subscription:
    event_type: EventType
    handler: EventHandler
    is_active: bool = True
    priority: int = 0


class EventBus:
    _instance: Optional['EventBus'] = None
    _lock: threading.Lock = threading.Lock()
    
    def __new__(cls) -> 'EventBus':
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._subscriptions: Dict[EventType, List[Subscription]] = {}
        self._global_subscriptions: List[Subscription] = []
        self._publish_lock: threading.Lock = threading.Lock()
        self._initialized = True
    
    def subscribe(
        self, 
        event_type: EventType, 
        handler: EventHandler,
        priority: int = 0
    ) -> Subscription:
        subscription = Subscription(
            event_type=event_type,
            handler=handler,
            priority=priority
        )
        
        with self._lock:
            if event_type not in self._subscriptions:
                self._subscriptions[event_type] = []
            self._subscriptions[event_type].append(subscription)
            self._subscriptions[event_type].sort(key=lambda s: s.priority, reverse=True)
        
        logger.debug(f"Subscribed to {event_type.name} with priority {priority}")
        return subscription
    
    def subscribe_all(self, handler: EventHandler, priority: int = 0) -> Subscription:
        subscription = Subscription(
            event_type=EventType.APPLICATION_STARTUP,
            handler=handler,
            priority=priority
        )
        
        with self._lock:
            self._global_subscriptions.append(subscription)
            self._global_subscriptions.sort(key=lambda s: s.priority, reverse=True)
        
        logger.debug("Subscribed to all events")
        return subscription
    
    def unsubscribe(self, subscription: Subscription) -> None:
        with self._lock:
            if subscription in self._global_subscriptions:
                self._global_subscriptions.remove(subscription)
            
            if subscription.event_type in self._subscriptions:
                if subscription in self._subscriptions[subscription.event_type]:
                    self._subscriptions[subscription.event_type].remove(subscription)
        
        subscription.is_active = False
        logger.debug(f"Unsubscribed from {subscription.event_type.name}")
    
    def publish(self, event: Event) -> None:
        with self._publish_lock:
            logger.debug(f"Publishing event: {event.event_type.name}")
            
            with self._lock:
                type_subscriptions = self._subscriptions.get(event.event_type, [])[:]
                global_subs = self._global_subscriptions[:]
            
            for subscription in global_subs:
                if subscription.is_active:
                    try:
                        subscription.handler(event)
                    except Exception as e:
                        logger.error(f"Error in global handler for {event.event_type.name}: {e}")
            
            for subscription in type_subscriptions:
                if subscription.is_active:
                    try:
                        subscription.handler(event)
                    except Exception as e:
                        logger.error(f"Error in handler for {event.event_type.name}: {e}")
    
    def publish_async(self, event: Event) -> None:
        thread = threading.Thread(
            target=self.publish,
            args=(event,),
            daemon=True
        )
        thread.start()
    
    def clear_all(self) -> None:
        with self._lock:
            self._subscriptions.clear()
            self._global_subscriptions.clear()
        logger.debug("All subscriptions cleared")


def get_event_bus() -> EventBus:
    return EventBus()
