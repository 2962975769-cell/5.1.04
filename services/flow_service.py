import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass, asdict

from core import (
    IService, DurationConstraints, FocusThresholds, 
    FlowAlgorithmParams, RecommendationThresholds,
    TimingIntervals,
    handle_errors
)
from core.events import FlowMetrics, SessionType

from .flow_repository import (
    IFlowRepository, FlowRepository, create_flow_repository,
    SessionData
)
from .flow_event_publisher import (
    IFlowEventPublisher, FlowEventPublisher, create_flow_event_publisher
)

logger = logging.getLogger(__name__)


@dataclass
class FocusHistoryEntry:
    timestamp: str
    focus_score: float


@dataclass
class SessionHistoryEntry:
    timestamp: str
    session_type: str
    duration: int
    avg_focus: float
    distraction_count: int


class IFlowService(IService):
    @property
    def current_work_duration(self) -> int:
        pass
    
    @property
    def current_break_duration(self) -> int:
        pass
    
    def add_focus_sample(self, focus_score: float, timestamp: Optional[str] = None) -> None:
        pass
    
    def record_session(
        self, 
        session_type: SessionType, 
        duration: int, 
        avg_focus: float,
        distraction_count: int = 0
    ) -> None:
        pass
    
    def adjust_durations(self) -> Tuple[int, int]:
        pass
    
    def get_metrics(self) -> FlowMetrics:
        pass
    
    def get_recommendations(self) -> List[str]:
        pass
    
    def get_statistics(self) -> Dict[str, Any]:
        pass
    
    def get_current_durations(self) -> Tuple[int, int]:
        pass


class FlowService(IFlowService):
    def __init__(
        self,
        repository: Optional[IFlowRepository] = None,
        event_publisher: Optional[IFlowEventPublisher] = None,
        data_dir: Optional[str] = None
    ):
        self._repository: IFlowRepository = repository or create_flow_repository(data_dir)
        self._event_publisher: IFlowEventPublisher = event_publisher or create_flow_event_publisher()
        
        self._is_initialized = False
        
        self._current_work_duration: int = DurationConstraints.DEFAULT_WORK_MINUTES * 60
        self._current_break_duration: int = DurationConstraints.DEFAULT_BREAK_MINUTES * 60
        
        self._min_work: int = DurationConstraints.MIN_WORK_MINUTES * 60
        self._max_work: int = DurationConstraints.MAX_WORK_MINUTES * 60
        self._min_break: int = DurationConstraints.MIN_BREAK_MINUTES * 60
        self._max_break: int = DurationConstraints.MAX_BREAK_MINUTES * 60
        
        self._focus_history: List[FocusHistoryEntry] = []
        self._session_history: List[SessionHistoryEntry] = []
        
        self._flow_score: float = FlowAlgorithmParams.DEFAULT_FLOW_SCORE
        self._average_focus: float = FlowAlgorithmParams.DEFAULT_AVG_FOCUS
        self._consistency_score: float = FlowAlgorithmParams.DEFAULT_CONSISTENCY_SCORE
    
    @property
    def current_work_duration(self) -> int:
        return self._current_work_duration
    
    @property
    def current_break_duration(self) -> int:
        return self._current_break_duration
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    @property
    def repository(self) -> IFlowRepository:
        return self._repository
    
    @property
    def event_publisher(self) -> IFlowEventPublisher:
        return self._event_publisher
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        self._repository.initialize()
        self._event_publisher.initialize()
        
        self._load_history_from_repository()
        
        self._is_initialized = True
        
        logger.info("FlowService initialized successfully")
        return True
    
    def _load_history_from_repository(self) -> None:
        settings = self._repository.load_settings(
            default_work=self._current_work_duration,
            default_break=self._current_break_duration
        )
        
        self._current_work_duration = settings.work_duration
        self._current_break_duration = settings.break_duration
        
        session_data_list = self._repository.load_session_history()
        for session_data in session_data_list:
            entry = SessionHistoryEntry(
                timestamp=session_data.timestamp,
                session_type=session_data.session_type,
                duration=session_data.duration,
                avg_focus=session_data.avg_focus,
                distraction_count=session_data.distraction_count
            )
            self._session_history.append(entry)
        
        logger.info(f"Loaded {len(self._session_history)} sessions from repository")
    
    def add_focus_sample(self, focus_score: float, timestamp: Optional[str] = None) -> None:
        if timestamp is None:
            timestamp = datetime.now().isoformat()
        
        entry = FocusHistoryEntry(
            timestamp=timestamp,
            focus_score=focus_score
        )
        
        self._focus_history.append(entry)
        
        if len(self._focus_history) > TimingIntervals.FOCUS_HISTORY_MAX_LENGTH:
            truncate_count = FlowAlgorithmParams.FOCUS_HISTORY_TRUNCATE_COUNT
            self._focus_history = self._focus_history[-truncate_count:]
        
        self._event_publisher.publish_focus_sample_recorded(
            timestamp=timestamp,
            focus_score=focus_score
        )
    
    def record_session(
        self, 
        session_type: SessionType, 
        duration: int, 
        avg_focus: float,
        distraction_count: int = 0
    ) -> None:
        session_type_str = (
            session_type.value 
            if isinstance(session_type, SessionType) 
            else str(session_type)
        )
        
        timestamp = datetime.now().isoformat()
        
        entry = SessionHistoryEntry(
            timestamp=timestamp,
            session_type=session_type_str,
            duration=duration,
            avg_focus=avg_focus,
            distraction_count=distraction_count
        )
        
        self._session_history.append(entry)
        
        session_data = SessionData(
            timestamp=entry.timestamp,
            session_type=entry.session_type,
            duration=entry.duration,
            avg_focus=entry.avg_focus,
            distraction_count=entry.distraction_count
        )
        self._repository.save_session(session_data)
        
        logger.info(
            f"Session recorded: type={entry.session_type}, "
            f"duration={duration}s, focus={avg_focus:.2f}, "
            f"distractions={distraction_count}"
        )
        
        self._event_publisher.publish_session_completed(
            timestamp=timestamp,
            session_type=session_type_str,
            duration=duration,
            avg_focus=avg_focus,
            distraction_count=distraction_count
        )
    
    def _calculate_metrics(self) -> None:
        if len(self._session_history) == 0:
            self._average_focus = FlowAlgorithmParams.DEFAULT_AVG_FOCUS
            self._consistency_score = FlowAlgorithmParams.DEFAULT_CONSISTENCY_SCORE
            self._flow_score = FlowAlgorithmParams.DEFAULT_FLOW_SCORE
            return
        
        work_sessions = [
            s for s in self._session_history 
            if s.session_type == SessionType.WORK.value
        ]
        
        if len(work_sessions) > 0:
            self._average_focus = sum(
                s.avg_focus for s in work_sessions
            ) / len(work_sessions)
            
            if len(work_sessions) >= FlowAlgorithmParams.MIN_SESSIONS_FOR_CONSISTENCY:
                recent = work_sessions[-FlowAlgorithmParams.HISTORY_SESSIONS_FOR_CONSISTENCY:]
                focus_values = [s.avg_focus for s in recent]
                
                if len(focus_values) > 1:
                    variance = sum(
                        (x - self._average_focus) ** 2 
                        for x in focus_values
                    ) / len(focus_values)
                    self._consistency_score = max(0.0, 1.0 - variance * 2.0)
                else:
                    self._consistency_score = FlowAlgorithmParams.DEFAULT_CONSISTENCY_SCORE
            else:
                self._consistency_score = FlowAlgorithmParams.DEFAULT_CONSISTENCY_SCORE
            
            self._flow_score = (
                self._average_focus * FlowAlgorithmParams.FLOW_SCORE_AVG_WEIGHT + 
                self._consistency_score * FlowAlgorithmParams.FLOW_SCORE_CONSISTENCY_WEIGHT
            )
        else:
            self._average_focus = FlowAlgorithmParams.DEFAULT_AVG_FOCUS
            self._consistency_score = FlowAlgorithmParams.DEFAULT_CONSISTENCY_SCORE
            self._flow_score = FlowAlgorithmParams.DEFAULT_FLOW_SCORE
        
        metrics = FlowMetrics(
            average_focus=self._average_focus,
            consistency_score=self._consistency_score,
            flow_score=self._flow_score,
            recommended_work_duration=self._current_work_duration,
            recommended_break_duration=self._current_break_duration
        )
        
        self._event_publisher.publish_flow_algorithm_updated(metrics)
    
    def adjust_durations(self) -> Tuple[int, int]:
        self._calculate_metrics()
        
        work_sessions = [
            s for s in self._session_history 
            if s.session_type == SessionType.WORK.value
        ]
        
        if len(work_sessions) == 0:
            return self._current_work_duration, self._current_break_duration
        
        recent_sessions = work_sessions[-FlowAlgorithmParams.RECENT_SESSIONS_COUNT:]
        if len(recent_sessions) == 0:
            return self._current_work_duration, self._current_break_duration
        
        recent_avg_focus = sum(
            s.avg_focus for s in recent_sessions
        ) / len(recent_sessions)
        
        recent_distractions = sum(
            s.distraction_count for s in recent_sessions
        )
        
        adjustment_factor = 0.0
        if recent_avg_focus >= FocusThresholds.FOCUS_HIGH:
            adjustment_factor = 1.0
        elif recent_avg_focus >= FocusThresholds.FOCUS_MEDIUM:
            adjustment_factor = 0.5
        elif recent_avg_focus < FocusThresholds.FOCUS_LOW:
            adjustment_factor = -1.0
        else:
            adjustment_factor = -0.5
        
        distraction_threshold = len(recent_sessions) * FlowAlgorithmParams.DISTRACTION_THRESHOLD_MULTIPLIER
        if recent_distractions > distraction_threshold:
            adjustment_factor -= 0.5
        
        base_work = DurationConstraints.DEFAULT_WORK_MINUTES * 60
        work_delta = int(
            adjustment_factor * FlowAlgorithmParams.ADJUSTMENT_INCREMENT_MINUTES * 60
        )
        
        new_work_duration = base_work + work_delta
        new_work_duration = max(
            self._min_work, 
            min(self._max_work, new_work_duration)
        )
        
        break_ratio = FlowAlgorithmParams.BREAK_RATIO_DEFAULT
        if recent_avg_focus >= FocusThresholds.FOCUS_HIGH:
            break_ratio = FlowAlgorithmParams.BREAK_RATIO_HIGH_FOCUS
        elif recent_avg_focus < FocusThresholds.FOCUS_LOW:
            break_ratio = FlowAlgorithmParams.BREAK_RATIO_LOW_FOCUS
        
        new_break_duration = int(new_work_duration * break_ratio)
        new_break_duration = max(
            self._min_break, 
            min(self._max_break, new_break_duration)
        )
        
        threshold = FlowAlgorithmParams.DURATION_ADJUSTMENT_THRESHOLD_SECONDS
        if abs(new_work_duration - self._current_work_duration) >= threshold:
            self._current_work_duration = new_work_duration
            self._current_break_duration = new_break_duration
            
            self._repository.save_settings(
                work_duration=self._current_work_duration,
                break_duration=self._current_break_duration
            )
            
            self._event_publisher.publish_durations_adjusted(
                work_duration=self._current_work_duration,
                break_duration=self._current_break_duration,
                reason="Focus-based adjustment"
            )
            
            logger.info(
                f"Durations adjusted: work={self._current_work_duration/60:.0f}min, "
                f"break={self._current_break_duration/60:.0f}min"
            )
        
        return self._current_work_duration, self._current_break_duration
    
    def get_metrics(self) -> FlowMetrics:
        self._calculate_metrics()
        return FlowMetrics(
            average_focus=self._average_focus,
            consistency_score=self._consistency_score,
            flow_score=self._flow_score,
            recommended_work_duration=self._current_work_duration,
            recommended_break_duration=self._current_break_duration
        )
    
    def get_recommendations(self) -> List[str]:
        self._calculate_metrics()
        
        recommendations = []
        
        if self._average_focus < RecommendationThresholds.AVG_FOCUS_LOW:
            recommendations.append("建议缩短工作时间段，增加休息频率")
        
        if self._consistency_score < RecommendationThresholds.CONSISTENCY_LOW:
            recommendations.append("专注度波动较大，建议在更安静的环境中工作")
        
        if self._flow_score > RecommendationThresholds.FLOW_SCORE_HIGH:
            recommendations.append("当前状态很好！可以考虑延长工作时间")
        elif self._flow_score < RecommendationThresholds.FLOW_SCORE_LOW:
            recommendations.append("建议先休息一段时间，调整状态后再工作")
        
        return recommendations
    
    def get_statistics(self) -> Dict[str, Any]:
        work_sessions = [
            s for s in self._session_history 
            if s.session_type == SessionType.WORK.value
        ]
        
        total_work_time = sum(s.duration for s in work_sessions)
        total_sessions = len(work_sessions)
        
        today = datetime.now().date()
        today_sessions = []
        
        for s in work_sessions:
            try:
                session_date = datetime.fromisoformat(s.timestamp).date()
                if session_date == today:
                    today_sessions.append(s)
            except (ValueError, TypeError) as e:
                logger.warning(f"Invalid timestamp in session: {e}")
                continue
        
        self._calculate_metrics()
        
        return {
            'total_work_minutes': total_work_time / 60,
            'total_sessions': total_sessions,
            'today_work_minutes': sum(s.duration for s in today_sessions) / 60,
            'today_sessions': len(today_sessions),
            'average_focus': self._average_focus,
            'consistency_score': self._consistency_score,
            'flow_score': self._flow_score,
            'current_work_duration': self._current_work_duration,
            'current_break_duration': self._current_break_duration
        }
    
    def get_current_durations(self) -> Tuple[int, int]:
        return self._current_work_duration, self._current_break_duration
    
    def shutdown(self) -> None:
        self._repository.save_settings(
            work_duration=self._current_work_duration,
            break_duration=self._current_break_duration
        )
        
        self._repository.shutdown()
        self._event_publisher.shutdown()
        
        logger.info("FlowService shutdown complete")


def create_flow_service(
    data_dir: Optional[str] = None,
    repository: Optional[IFlowRepository] = None,
    event_publisher: Optional[IFlowEventPublisher] = None
) -> FlowService:
    if repository is None:
        repository = create_flow_repository(data_dir)
    
    if event_publisher is None:
        event_publisher = create_flow_event_publisher()
    
    service = FlowService(
        repository=repository,
        event_publisher=event_publisher,
        data_dir=data_dir
    )
    service.initialize()
    return service
