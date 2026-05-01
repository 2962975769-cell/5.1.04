import os
import json
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    logging.warning("pandas not available, some features may be limited")

from core import (
    IService, Event, EventType, get_event_bus,
    DurationConstraints, FocusThresholds, FlowAlgorithmParams,
    FilePaths, TimingIntervals,
    handle_errors, safe_context
)
from core.events import FlowMetrics, SessionType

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


class FlowService(IFlowService):
    def __init__(self, data_dir: Optional[str] = None):
        self._data_dir = data_dir or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            FilePaths.DATA_DIR_NAME
        )
        self._is_initialized = False
        
        self._current_work_duration = DurationConstraints.DEFAULT_WORK_MINUTES * 60
        self._current_break_duration = DurationConstraints.DEFAULT_BREAK_MINUTES * 60
        
        self._min_work = DurationConstraints.MIN_WORK_MINUTES * 60
        self._max_work = DurationConstraints.MAX_WORK_MINUTES * 60
        self._min_break = DurationConstraints.MIN_BREAK_MINUTES * 60
        self._max_break = DurationConstraints.MAX_BREAK_MINUTES * 60
        
        self._focus_history: List[FocusHistoryEntry] = []
        self._session_history: List[SessionHistoryEntry] = []
        
        self._flow_score = 0.0
        self._average_focus = 0.5
        self._consistency_score = 0.5
        
        self._event_bus = get_event_bus()
    
    @property
    def current_work_duration(self) -> int:
        return self._current_work_duration
    
    @property
    def current_break_duration(self) -> int:
        return self._current_break_duration
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    def _get_history_file_path(self) -> str:
        return os.path.join(self._data_dir, FilePaths.HISTORY_FILE_NAME)
    
    def _get_settings_file_path(self) -> str:
        return os.path.join(self._data_dir, FilePaths.SETTINGS_FILE_NAME)
    
    def _ensure_data_dir(self) -> None:
        os.makedirs(self._data_dir, exist_ok=True)
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        self._ensure_data_dir()
        self._load_history()
        self._is_initialized = True
        
        logger.info("Flow service initialized")
        return True
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def _load_history(self) -> None:
        history_file = self._get_history_file_path()
        settings_file = self._get_settings_file_path()
        
        if PANDAS_AVAILABLE and os.path.exists(history_file):
            try:
                df = pd.read_csv(history_file)
                if not df.empty:
                    for _, row in df.iterrows():
                        entry = SessionHistoryEntry(
                            timestamp=str(row.get('timestamp', '')),
                            session_type=str(row.get('type', 'work')),
                            duration=int(row.get('duration', 0)),
                            avg_focus=float(row.get('avg_focus', 0.5)),
                            distraction_count=int(row.get('distraction_count', 0))
                        )
                        self._session_history.append(entry)
            except Exception as e:
                logger.warning(f"Error loading session history: {e}")
        
        if os.path.exists(settings_file):
            try:
                with open(settings_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                    self._current_work_duration = settings.get(
                        'work_duration', 
                        self._current_work_duration
                    )
                    self._current_break_duration = settings.get(
                        'break_duration', 
                        self._current_break_duration
                    )
            except Exception as e:
                logger.warning(f"Error loading flow settings: {e}")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def _save_settings(self) -> None:
        settings_file = self._get_settings_file_path()
        try:
            with open(settings_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'work_duration': self._current_work_duration,
                    'break_duration': self._current_break_duration
                }, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving flow settings: {e}")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def _save_session(self, session: SessionHistoryEntry) -> None:
        if not PANDAS_AVAILABLE:
            return
        
        history_file = self._get_history_file_path()
        try:
            df = pd.DataFrame([asdict(session)])
            
            if not os.path.exists(history_file):
                df.to_csv(history_file, index=False, mode='w')
            else:
                df.to_csv(history_file, index=False, mode='a', header=False)
        except Exception as e:
            logger.error(f"Error saving session: {e}")
    
    def add_focus_sample(self, focus_score: float, timestamp: Optional[str] = None) -> None:
        if timestamp is None:
            timestamp = datetime.now().isoformat()
        
        entry = FocusHistoryEntry(
            timestamp=timestamp,
            focus_score=focus_score
        )
        
        self._focus_history.append(entry)
        
        if len(self._focus_history) > TimingIntervals.FOCUS_HISTORY_MAX_LENGTH:
            self._focus_history = self._focus_history[-500:]
        
        self._event_bus.publish(Event(
            event_type=EventType.FOCUS_SAMPLE_RECORDED,
            data={
                "timestamp": timestamp,
                "focus_score": focus_score
            }
        ))
    
    def record_session(
        self, 
        session_type: SessionType, 
        duration: int, 
        avg_focus: float,
        distraction_count: int = 0
    ) -> None:
        entry = SessionHistoryEntry(
            timestamp=datetime.now().isoformat(),
            session_type=session_type.value if isinstance(session_type, SessionType) else str(session_type),
            duration=duration,
            avg_focus=avg_focus,
            distraction_count=distraction_count
        )
        
        self._session_history.append(entry)
        self._save_session(entry)
        
        logger.info(
            f"Session recorded: type={entry.session_type}, "
            f"duration={duration}s, focus={avg_focus:.2f}, "
            f"distractions={distraction_count}"
        )
        
        self._event_bus.publish(Event(
            event_type=EventType.SESSION_COMPLETED,
            data=asdict(entry)
        ))
    
    def _calculate_metrics(self) -> None:
        if len(self._session_history) == 0:
            self._average_focus = 0.5
            self._consistency_score = 0.5
            self._flow_score = 0.5
            return
        
        work_sessions = [
            s for s in self._session_history 
            if s.session_type == SessionType.WORK.value
        ]
        
        if len(work_sessions) > 0:
            self._average_focus = sum(
                s.avg_focus for s in work_sessions
            ) / len(work_sessions)
            
            if len(work_sessions) >= 3:
                recent = work_sessions[-FlowAlgorithmParams.HISTORY_SESSIONS_FOR_CONSISTENCY:]
                focus_values = [s.avg_focus for s in recent]
                
                if len(focus_values) > 1:
                    variance = sum(
                        (x - self._average_focus) ** 2 
                        for x in focus_values
                    ) / len(focus_values)
                    self._consistency_score = max(0.0, 1.0 - variance * 2.0)
                else:
                    self._consistency_score = 0.5
            else:
                self._consistency_score = 0.5
            
            self._flow_score = (
                self._average_focus * 0.6 + 
                self._consistency_score * 0.4
            )
        else:
            self._average_focus = 0.5
            self._consistency_score = 0.5
            self._flow_score = 0.5
        
        self._event_bus.publish(Event(
            event_type=EventType.FLOW_ALGORITHM_UPDATED,
            data={
                "average_focus": self._average_focus,
                "consistency_score": self._consistency_score,
                "flow_score": self._flow_score
            }
        ))
    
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
        
        if recent_distractions > len(recent_sessions) * 2:
            adjustment_factor -= 0.5
        
        base_work = DurationConstraints.DEFAULT_WORK_MINUTES * 60
        work_delta = int(adjustment_factor * FlowAlgorithmParams.ADJUSTMENT_INCREMENT_MINUTES * 60)
        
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
        
        if abs(new_work_duration - self._current_work_duration) >= 60:
            self._current_work_duration = new_work_duration
            self._current_break_duration = new_break_duration
            self._save_settings()
            
            self._event_bus.publish(Event(
                event_type=EventType.DURATIONS_ADJUSTED,
                data={
                    "work_duration": self._current_work_duration,
                    "break_duration": self._current_break_duration,
                    "reason": "Focus-based adjustment"
                }
            ))
            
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
        
        if self._average_focus < 0.5:
            recommendations.append("建议缩短工作时间段，增加休息频率")
        
        if self._consistency_score < 0.4:
            recommendations.append("专注度波动较大，建议在更安静的环境中工作")
        
        if self._flow_score > 0.8:
            recommendations.append("当前状态很好！可以考虑延长工作时间")
        elif self._flow_score < 0.3:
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
            except Exception:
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
        self._save_settings()
        logger.info("Flow service shutdown complete")


def create_flow_service(data_dir: Optional[str] = None) -> FlowService:
    service = FlowService(data_dir)
    service.initialize()
    return service
