import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import asdict
from datetime import datetime

from core import (
    IService, Event, EventType, EventBus, get_event_bus,
    handle_errors
)
from core.events import FlowMetrics

logger = logging.getLogger(__name__)


class IFlowEventPublisher(IService, ABC):
    @abstractmethod
    def publish_focus_sample_recorded(
        self, 
        timestamp: str, 
        focus_score: float
    ) -> None:
        pass
    
    @abstractmethod
    def publish_session_completed(
        self, 
        timestamp: str,
        session_type: str,
        duration: int,
        avg_focus: float,
        distraction_count: int
    ) -> None:
        pass
    
    @abstractmethod
    def publish_flow_algorithm_updated(
        self,
        metrics: FlowMetrics
    ) -> None:
        pass
    
    @abstractmethod
    def publish_durations_adjusted(
        self,
        work_duration: int,
        break_duration: int,
        reason: Optional[str] = None
    ) -> None:
        pass


class FlowEventPublisher(IFlowEventPublisher):
    def __init__(self, event_bus: Optional[EventBus] = None):
        self._event_bus = event_bus or get_event_bus()
        self._is_initialized = False
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    @property
    def event_bus(self) -> EventBus:
        return self._event_bus
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=False,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        self._is_initialized = True
        logger.info("FlowEventPublisher initialized")
        return True
    
    def _publish_event(self, event_type: EventType, data: Dict[str, Any]) -> None:
        try:
            event = Event(
                event_type=event_type,
                data=data,
                source="FlowService"
            )
            self._event_bus.publish(event)
            logger.debug(f"Published event: {event_type.name}")
        except Exception as e:
            logger.error(f"Failed to publish event {event_type.name}: {e}")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def publish_focus_sample_recorded(
        self, 
        timestamp: str, 
        focus_score: float
    ) -> None:
        data = {
            "timestamp": timestamp,
            "focus_score": focus_score
        }
        self._publish_event(EventType.FOCUS_SAMPLE_RECORDED, data)
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def publish_session_completed(
        self, 
        timestamp: str,
        session_type: str,
        duration: int,
        avg_focus: float,
        distraction_count: int
    ) -> None:
        data = {
            "timestamp": timestamp,
            "type": session_type,
            "duration": duration,
            "avg_focus": avg_focus,
            "distraction_count": distraction_count
        }
        self._publish_event(EventType.SESSION_COMPLETED, data)
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def publish_flow_algorithm_updated(
        self,
        metrics: FlowMetrics
    ) -> None:
        data = {
            "average_focus": metrics.average_focus,
            "consistency_score": metrics.consistency_score,
            "flow_score": metrics.flow_score,
            "recommended_work_duration": metrics.recommended_work_duration,
            "recommended_break_duration": metrics.recommended_break_duration
        }
        self._publish_event(EventType.FLOW_ALGORITHM_UPDATED, data)
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def publish_durations_adjusted(
        self,
        work_duration: int,
        break_duration: int,
        reason: Optional[str] = None
    ) -> None:
        data = {
            "work_duration": work_duration,
            "break_duration": break_duration,
            "reason": reason or "Focus-based adjustment"
        }
        self._publish_event(EventType.DURATIONS_ADJUSTED, data)
    
    def shutdown(self) -> None:
        logger.info("FlowEventPublisher shutdown complete")


def create_flow_event_publisher(event_bus: Optional[EventBus] = None) -> FlowEventPublisher:
    publisher = FlowEventPublisher(event_bus)
    publisher.initialize()
    return publisher
