from enum import Enum, auto
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional, List


class EventType(Enum):
    APPLICATION_STARTUP = auto()
    APPLICATION_SHUTDOWN = auto()
    
    SESSION_STARTED = auto()
    SESSION_PAUSED = auto()
    SESSION_RESUMED = auto()
    SESSION_COMPLETED = auto()
    SESSION_CANCELLED = auto()
    
    TIMER_TICK = auto()
    
    FOCUS_SAMPLE_RECORDED = auto()
    FOCUS_SCORE_UPDATED = auto()
    DISTRACTION_DETECTED = auto()
    
    VISUAL_MONITOR_STARTED = auto()
    VISUAL_MONITOR_STOPPED = auto()
    VISUAL_FOCUS_UPDATED = auto()
    
    AUDIO_MONITOR_STARTED = auto()
    AUDIO_MONITOR_STOPPED = auto()
    AUDIO_CALIBRATION_STARTED = auto()
    AUDIO_CALIBRATION_COMPLETED = auto()
    NOISE_LEVEL_UPDATED = auto()
    
    SHIELD_ACTIVATED = auto()
    SHIELD_DEACTIVATED = auto()
    
    FLOW_ALGORITHM_UPDATED = auto()
    DURATIONS_ADJUSTED = auto()
    
    REPORT_GENERATION_STARTED = auto()
    REPORT_GENERATION_COMPLETED = auto()
    
    ERROR_OCCURRED = auto()
    WARNING_RAISED = auto()
    
    UI_STATE_CHANGED = auto()
    USER_NOTIFICATION = auto()


class SessionType(Enum):
    WORK = "work"
    BREAK = "break"


class SessionState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"


@dataclass
class Event:
    event_type: EventType
    timestamp: datetime = field(default_factory=datetime.now)
    data: Dict[str, Any] = field(default_factory=dict)
    source: Optional[str] = None
    
    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)


@dataclass
class FocusSample:
    timestamp: datetime
    visual_focus: float
    noise_level: float
    overall_focus: float
    distraction_reasons: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "visual_focus": self.visual_focus,
            "noise_level": self.noise_level,
            "overall_focus": self.overall_focus,
            "distraction_reasons": self.distraction_reasons
        }


@dataclass
class SessionRecord:
    session_type: SessionType
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_seconds: int = 0
    avg_focus: float = 0.0
    distraction_count: int = 0
    samples: List[FocusSample] = field(default_factory=list)
    
    def mark_complete(self, end_time: Optional[datetime] = None):
        self.end_time = end_time or datetime.now()
        if self.start_time and self.end_time:
            self.duration_seconds = int((self.end_time - self.start_time).total_seconds())
        
        if self.samples:
            self.avg_focus = sum(s.overall_focus for s in self.samples) / len(self.samples)
            self.distraction_count = sum(1 for s in self.samples if len(s.distraction_reasons) > 0)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_type": self.session_type.value,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "duration_seconds": self.duration_seconds,
            "avg_focus": self.avg_focus,
            "distraction_count": self.distraction_count
        }


@dataclass
class MonitorStatus:
    is_active: bool = False
    is_available: bool = True
    last_error: Optional[str] = None


@dataclass
class VisualStatus(MonitorStatus):
    face_detected: bool = False
    gaze_direction: str = "center"
    head_movement: float = 0.0
    focus_score: float = 1.0
    distraction_reasons: List[str] = field(default_factory=list)


@dataclass
class AudioStatus(MonitorStatus):
    current_volume: float = 0.0
    avg_volume: float = 0.0
    peak_volume: float = 0.0
    noise_level: float = 0.0
    is_noisy: bool = False
    noise_duration: float = 0.0
    baseline: Optional[float] = None
    is_calibrated: bool = False


@dataclass
class FlowMetrics:
    average_focus: float = 0.5
    consistency_score: float = 0.5
    flow_score: float = 0.5
    recommended_work_duration: int = 0
    recommended_break_duration: int = 0
