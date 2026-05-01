import tkinter as tk
from tkinter import ttk
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime
import threading
import logging

from core import (
    Event, EventType, SessionType, SessionState,
    TimingIntervals, DurationConstraints, ColorPalette,
    WindowDimensions, UIConstants, FocusThresholds,
    get_event_bus, handle_errors
)
from services import (
    IMonitorCoordinator, IShieldService, IFlowService
)

logger = logging.getLogger(__name__)


@dataclass
class TimerState:
    session_type: SessionType = SessionType.WORK
    session_state: SessionState = SessionState.IDLE
    remaining_seconds: int = DurationConstraints.DEFAULT_WORK_MINUTES * 60
    total_duration: int = DurationConstraints.DEFAULT_WORK_MINUTES * 60
    is_paused: bool = False


@dataclass
class MonitorDisplayState:
    visual_focus: float = 1.0
    noise_level: float = 0.0
    overall_focus: float = 1.0
    distraction_count: int = 0
    distraction_reasons: List[str] = field(default_factory=list)


@dataclass
class SessionRecordingState:
    samples: List[Dict[str, Any]] = field(default_factory=list)
    session_start_time: Optional[datetime] = None
    current_distraction_count: int = 0


class MainViewModel:
    def __init__(
        self,
        monitor_coordinator: Optional[IMonitorCoordinator] = None,
        shield_service: Optional[IShieldService] = None,
        flow_service: Optional[IFlowService] = None
    ):
        self._monitor = monitor_coordinator
        self._shield = shield_service
        self._flow = flow_service
        
        self._timer_state = TimerState()
        self._display_state = MonitorDisplayState()
        self._recording_state = SessionRecordingState()
        
        self._event_bus = get_event_bus()
        self._setup_event_handlers()
        
        self._is_running = False
        self._monitoring_timer_id: Optional[str] = None
        self._ui_timer_id: Optional[str] = None
        
        self._callbacks: Dict[str, List[Callable]] = {
            'timer_updated': [],
            'monitor_updated': [],
            'session_changed': [],
            'status_message': [],
            'stats_updated': []
        }
        
        self._lock = threading.Lock()
    
    def _setup_event_handlers(self) -> None:
        self._event_bus.subscribe(EventType.SESSION_COMPLETED, self._on_session_completed)
        self._event_bus.subscribe(EventType.DURATIONS_ADJUSTED, self._on_durations_adjusted)
        self._event_bus.subscribe(EventType.SHIELD_ACTIVATED, self._on_shield_activated)
        self._event_bus.subscribe(EventType.SHIELD_DEACTIVATED, self._on_shield_deactivated)
        self._event_bus.subscribe(EventType.FOCUS_SAMPLE_RECORDED, self._on_focus_sample)
    
    def set_services(
        self,
        monitor: Optional[IMonitorCoordinator] = None,
        shield: Optional[IShieldService] = None,
        flow: Optional[IFlowService] = None
    ) -> None:
        if monitor:
            self._monitor = monitor
        if shield:
            self._shield = shield
        if flow:
            self._flow = flow
    
    def bind_callback(self, event_name: str, callback: Callable) -> None:
        if event_name in self._callbacks:
            self._callbacks[event_name].append(callback)
    
    def _notify_callbacks(self, event_name: str, *args, **kwargs) -> None:
        if event_name in self._callbacks:
            for callback in self._callbacks[event_name]:
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    logger.error(f"Error in callback for {event_name}: {e}")
    
    def get_work_duration(self) -> int:
        if self._flow:
            return self._flow.current_work_duration
        return DurationConstraints.DEFAULT_WORK_MINUTES * 60
    
    def get_break_duration(self) -> int:
        if self._flow:
            return self._flow.current_break_duration
        return DurationConstraints.DEFAULT_BREAK_MINUTES * 60
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def start_work_session(self) -> bool:
        duration = self.get_work_duration()
        return self._start_session(SessionType.WORK, duration)
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def start_break_session(self) -> bool:
        duration = self.get_break_duration()
        return self._start_session(SessionType.BREAK, duration)
    
    def _start_session(self, session_type: SessionType, duration: int) -> bool:
        self._timer_state.session_type = session_type
        self._timer_state.session_state = SessionState.RUNNING
        self._timer_state.total_duration = duration
        self._timer_state.remaining_seconds = duration
        self._timer_state.is_paused = False
        
        self._recording_state = SessionRecordingState(
            session_start_time=datetime.now(),
            current_distraction_count=0
        )
        
        if session_type == SessionType.WORK:
            if self._monitor:
                self._monitor.start_monitoring()
            self._start_monitoring_loop()
        
        self._event_bus.publish(Event(
            event_type=EventType.SESSION_STARTED,
            data={
                "session_type": session_type.value,
                "duration": duration
            }
        ))
        
        self._notify_callbacks('session_changed', self._timer_state)
        self._start_timer_loop()
        
        return True
    
    def _start_timer_loop(self) -> None:
        self._is_running = True
        self._timer_tick()
    
    def _timer_tick(self) -> None:
        if not self._is_running:
            return
        
        if self._timer_state.is_paused:
            self._ui_timer_id = self._schedule_ui_update(self._timer_tick)
            return
        
        if self._timer_state.remaining_seconds > 0:
            self._timer_state.remaining_seconds -= 1
            self._notify_callbacks('timer_updated', self._timer_state)
            self._ui_timer_id = self._schedule_ui_update(self._timer_tick)
        else:
            self._on_timer_complete()
    
    def _schedule_ui_update(self, callback: Callable, delay_ms: int = 1000) -> str:
        return f"scheduled_{callback.__name__}_{datetime.now().timestamp()}"
    
    def _on_timer_complete(self) -> None:
        self._is_running = False
        
        if self._timer_state.session_type == SessionType.WORK:
            if self._recording_state.samples:
                avg_focus = sum(
                    s.get('overall_focus', 0.5) 
                    for s in self._recording_state.samples
                ) / len(self._recording_state.samples)
            else:
                avg_focus = 0.5
            
            if self._flow:
                self._flow.record_session(
                    session_type=self._timer_state.session_type,
                    duration=self._timer_state.total_duration,
                    avg_focus=avg_focus,
                    distraction_count=self._recording_state.current_distraction_count
                )
                self._flow.adjust_durations()
            
            if self._monitor:
                self._monitor.stop_monitoring()
            
            if self._shield:
                self._shield.deactivate()
        
        self._timer_state.session_state = SessionState.COMPLETED
        
        self._event_bus.publish(Event(
            event_type=EventType.SESSION_COMPLETED,
            data={
                "session_type": self._timer_state.session_type.value,
                "duration": self._timer_state.total_duration
            }
        ))
        
        self._notify_callbacks('session_changed', self._timer_state)
    
    def toggle_pause(self) -> None:
        self._timer_state.is_paused = not self._timer_state.is_paused
        
        if self._timer_state.is_paused:
            self._timer_state.session_state = SessionState.PAUSED
        else:
            self._timer_state.session_state = SessionState.RUNNING
        
        self._notify_callbacks('session_changed', self._timer_state)
    
    def reset(self) -> None:
        self._is_running = False
        
        if self._monitor:
            self._monitor.stop_monitoring()
        
        if self._shield:
            self._shield.deactivate()
        
        work_duration = self.get_work_duration()
        self._timer_state = TimerState(
            remaining_seconds=work_duration,
            total_duration=work_duration
        )
        
        self._notify_callbacks('session_changed', self._timer_state)
        self._notify_callbacks('timer_updated', self._timer_state)
    
    def _start_monitoring_loop(self) -> None:
        self._monitoring_update()
    
    def _monitoring_update(self) -> None:
        if not self._is_running or self._timer_state.is_paused:
            self._monitoring_timer_id = self._schedule_monitoring_update()
            return
        
        if self._monitor:
            overall_focus = self._monitor.calculate_overall_focus()
            combined = self._monitor.get_combined_status()
            reasons = self._monitor.get_distraction_reasons()
            
            visual_status = combined.get('visual')
            audio_status = combined.get('audio')
            
            self._display_state.visual_focus = (
                visual_status.focus_score if visual_status else 1.0
            )
            self._display_state.noise_level = (
                audio_status.noise_level if audio_status else 0.0
            )
            self._display_state.overall_focus = overall_focus
            self._display_state.distraction_reasons = reasons
            
            sample = {
                'timestamp': datetime.now().isoformat(),
                'visual_focus': self._display_state.visual_focus,
                'noise_level': self._display_state.noise_level,
                'overall_focus': overall_focus,
                'distraction_reasons': reasons
            }
            self._recording_state.samples.append(sample)
            
            if len(reasons) > 0:
                self._display_state.distraction_count += 1
                self._recording_state.current_distraction_count += 1
                self._notify_callbacks(
                    'status_message', 
                    f"分心检测: {', '.join(reasons)}"
                )
            
            if self._shield:
                visual_reasons = visual_status.distraction_reasons if visual_status else []
                audio_reasons = ["High environmental noise"] if (audio_status and audio_status.is_noisy) else []
                
                self._shield.update_based_on_focus(
                    overall_focus,
                    visual_reasons,
                    audio_reasons
                )
            
            if self._flow:
                self._flow.add_focus_sample(overall_focus)
            
            self._notify_callbacks('monitor_updated', self._display_state)
        
        self._monitoring_timer_id = self._schedule_monitoring_update()
    
    def _schedule_monitoring_update(self) -> str:
        return f"monitoring_{datetime.now().timestamp()}"
    
    def calibrate_audio(self, duration_seconds: float = 3.0) -> bool:
        if not self._monitor:
            logger.warning("Monitor coordinator not available")
            return False
        
        if self._monitor._audio_service:
            return self._monitor._audio_service.calibrate(duration_seconds)
        
        return False
    
    def get_statistics(self) -> Dict[str, Any]:
        if self._flow:
            return self._flow.get_statistics()
        return {}
    
    def get_recommendations(self) -> List[str]:
        if self._flow:
            return self._flow.get_recommendations()
        return []
    
    def enable_visual_monitoring(self, enabled: bool) -> None:
        if self._monitor:
            self._monitor.enable_visual = enabled
    
    def enable_audio_monitoring(self, enabled: bool) -> None:
        if self._monitor:
            self._monitor.enable_audio = enabled
    
    def _on_session_completed(self, event: Event) -> None:
        pass
    
    def _on_durations_adjusted(self, event: Event) -> None:
        self._notify_callbacks('stats_updated', event.data)
    
    def _on_shield_activated(self, event: Event) -> None:
        level = event.get('level', 0)
        reasons = event.get('reasons', [])
        self._notify_callbacks(
            'status_message', 
            f"干扰屏蔽已激活 (级别{level}): {', '.join(reasons)}"
        )
    
    def _on_shield_deactivated(self, event: Event) -> None:
        self._notify_callbacks('status_message', "干扰屏蔽已解除")
    
    def _on_focus_sample(self, event: Event) -> None:
        pass
    
    def get_timer_state(self) -> TimerState:
        return self._timer_state
    
    def get_display_state(self) -> MonitorDisplayState:
        return self._display_state
    
    def get_recording_state(self) -> SessionRecordingState:
        return self._recording_state
    
    def is_session_active(self) -> bool:
        return self._timer_state.session_state in (
            SessionState.RUNNING, SessionState.PAUSED
        )
    
    def is_paused(self) -> bool:
        return self._timer_state.is_paused
    
    def shutdown(self) -> None:
        self._is_running = False
        self.reset()
        logger.info("MainViewModel shutdown complete")
