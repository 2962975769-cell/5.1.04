import threading
import logging
import time
from typing import Optional, Dict, Any, List
from datetime import datetime

from core import (
    IService, Event, EventType, get_event_bus,
    TimingIntervals, NoiseThresholds,
    FocusSample, VisualStatus, AudioStatus,
    handle_errors
)
from services.abstractions import (
    ICameraService, IAudioService, IMonitorCoordinator
)

logger = logging.getLogger(__name__)


class MonitorCoordinator(IMonitorCoordinator):
    def __init__(
        self, 
        camera_service: Optional[ICameraService] = None,
        audio_service: Optional[IAudioService] = None
    ):
        self._camera_service = camera_service
        self._audio_service = audio_service
        
        self._is_monitoring = False
        self._is_initialized = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        
        self._last_visual_check = 0.0
        self._last_audio_check = 0.0
        
        self._visual_status = VisualStatus()
        self._audio_status = AudioStatus()
        
        self._enable_visual = True
        self._enable_audio = True
        
        self._event_bus = get_event_bus()
        self._setup_event_handlers()
    
    def _setup_event_handlers(self) -> None:
        self._event_bus.subscribe(
            EventType.VISUAL_FOCUS_UPDATED,
            self._on_visual_focus_updated
        )
        self._event_bus.subscribe(
            EventType.NOISE_LEVEL_UPDATED,
            self._on_noise_level_updated
        )
    
    def _on_visual_focus_updated(self, event: Event) -> None:
        pass
    
    def _on_noise_level_updated(self, event: Event) -> None:
        pass
    
    @property
    def is_monitoring(self) -> bool:
        return self._is_monitoring
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    @property
    def enable_visual(self) -> bool:
        return self._enable_visual
    
    @enable_visual.setter
    def enable_visual(self, value: bool) -> None:
        self._enable_visual = value
        logger.info(f"Visual monitoring {'enabled' if value else 'disabled'}")
    
    @property
    def enable_audio(self) -> bool:
        return self._enable_audio
    
    @enable_audio.setter
    def enable_audio(self, value: bool) -> None:
        self._enable_audio = value
        logger.info(f"Audio monitoring {'enabled' if value else 'disabled'}")
    
    def set_camera_service(self, service: ICameraService) -> None:
        self._camera_service = service
    
    def set_audio_service(self, service: IAudioService) -> None:
        self._audio_service = service
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        if self._camera_service is None:
            from services.camera_service import create_camera_service
            self._camera_service = create_camera_service()
        
        if self._audio_service is None:
            from services.audio_service import create_audio_service
            self._audio_service = create_audio_service()
        
        self._is_initialized = True
        logger.info("Monitor coordinator initialized")
        return True
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def start_monitoring(self) -> bool:
        if not self._is_initialized:
            self.initialize()
        
        if self._is_monitoring:
            return True
        
        success = True
        
        if self._enable_visual and self._camera_service:
            if not self._camera_service.start():
                logger.warning("Camera service failed to start")
                success = False
        
        if self._enable_audio and self._audio_service:
            if not self._audio_service.start_monitoring():
                logger.warning("Audio service failed to start")
        
        self._is_monitoring = True
        self._monitor_thread = threading.Thread(
            target=self._monitoring_loop,
            daemon=True,
            name="MonitorCoordinatorThread"
        )
        self._monitor_thread.start()
        
        logger.info("Monitor coordinator started")
        return success
    
    def stop_monitoring(self) -> None:
        if not self._is_monitoring:
            return
        
        self._is_monitoring = False
        
        if self._monitor_thread is not None:
            try:
                self._monitor_thread.join(timeout=2.0)
            except Exception:
                pass
            self._monitor_thread = None
        
        if self._camera_service:
            self._camera_service.stop()
        
        if self._audio_service:
            self._audio_service.stop_monitoring()
        
        logger.info("Monitor coordinator stopped")
    
    def _monitoring_loop(self) -> None:
        while self._is_monitoring:
            try:
                self._check_sensors()
                time.sleep(TimingIntervals.MONITORING_LOOP_INTERVAL_MS / 1000.0)
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                time.sleep(0.5)
    
    def _check_sensors(self) -> None:
        current_time = time.time()
        
        if self._enable_visual and self._camera_service:
            check_interval = TimingIntervals.VISUAL_CHECK_INTERVAL_MS / 1000.0
            if current_time - self._last_visual_check >= check_interval:
                frame = self._camera_service.capture_frame()
                if frame is not None:
                    self._visual_status = self._camera_service.analyze_frame(frame)
                self._last_visual_check = current_time
        
        if self._enable_audio and self._audio_service:
            check_interval = TimingIntervals.AUDIO_CHECK_INTERVAL_MS / 1000.0
            if current_time - self._last_audio_check >= check_interval:
                self._audio_status = self._audio_service.get_status()
                self._last_audio_check = current_time
    
    def get_combined_status(self) -> Dict[str, Any]:
        return {
            "visual": self._visual_status,
            "audio": self._audio_status,
            "is_monitoring": self._is_monitoring,
            "enable_visual": self._enable_visual,
            "enable_audio": self._enable_audio
        }
    
    def calculate_overall_focus(self) -> float:
        visual_focus = self._visual_status.focus_score if self._visual_status else 1.0
        noise_impact = 0.0
        
        if self._audio_service and self._audio_status.is_noisy:
            noise_impact = min(1.0, self._audio_status.noise_level * NoiseThresholds.NOISE_IMPACT_FACTOR)
        
        overall_focus = visual_focus * (1.0 - noise_impact)
        return max(0.0, min(1.0, overall_focus))
    
    def get_distraction_reasons(self) -> List[str]:
        reasons = []
        
        if self._visual_status.distraction_reasons:
            reasons.extend(self._visual_status.distraction_reasons)
        
        if self._audio_status.is_noisy:
            reasons.append("High environmental noise")
        
        return reasons
    
    def get_latest_focus_sample(self) -> FocusSample:
        return FocusSample(
            timestamp=datetime.now(),
            visual_focus=self._visual_status.focus_score,
            noise_level=self._audio_status.noise_level,
            overall_focus=self.calculate_overall_focus(),
            distraction_reasons=self.get_distraction_reasons()
        )
    
    def shutdown(self) -> None:
        self.stop_monitoring()
        logger.info("Monitor coordinator shutdown complete")


def create_monitor_coordinator() -> MonitorCoordinator:
    coordinator = MonitorCoordinator()
    coordinator.initialize()
    return coordinator
