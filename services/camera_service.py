import cv2
import numpy as np
import logging
from typing import Optional, Any, Tuple

from core import (
    IService, VisualStatus, Event, EventType, get_event_bus,
    VisualConfig, FocusThresholds, HardwareDefaults,
    CameraError, handle_errors, hardware_fallback
)
from services.abstractions import ICameraService

logger = logging.getLogger(__name__)


class CameraService(ICameraService):
    def __init__(self, camera_index: Optional[int] = None):
        self._camera_index = camera_index if camera_index is not None else HardwareDefaults.DEFAULT_CAMERA_INDEX
        self._cap: Optional[Any] = None
        self._face_cascade: Optional[Any] = None
        self._is_running = False
        self._is_initialized = False
        self._is_available = True
        self._last_error: Optional[str] = None
        
        self._face_detected = False
        self._face_position: Optional[Tuple[int, int]] = None
        self._face_size = 0
        self._gaze_direction = "center"
        self._head_movement = 0.0
        self._last_face_position: Optional[Tuple[int, int]] = None
        
        self._focus_score = 1.0
        self._distraction_reasons: list = []
        
        self._event_bus = get_event_bus()
        self._init_cascade()
    
    @property
    def is_running(self) -> bool:
        return self._is_running
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    @property
    def is_available(self) -> bool:
        return self._is_available
    
    def _init_cascade(self) -> None:
        try:
            cascade_paths = [
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml",
                "haarcascade_frontalface_default.xml"
            ]
            for path in cascade_paths:
                try:
                    self._face_cascade = cv2.CascadeClassifier(path)
                    if self._face_cascade and not self._face_cascade.empty():
                        logger.debug(f"Face cascade loaded from: {path}")
                        break
                except Exception:
                    continue
                    
            if self._face_cascade is None or self._face_cascade.empty():
                self._is_available = False
                logger.warning("Face cascade could not be loaded")
        except Exception as e:
            self._is_available = False
            self._last_error = str(e)
            logger.warning(f"Could not load face cascade: {e}")
            self._face_cascade = None
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        if not self._is_available:
            logger.warning("Camera service is unavailable")
            return False
        
        self._is_initialized = True
        logger.info("Camera service initialized")
        return True
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def start(self) -> bool:
        if not self._is_available:
            logger.warning("Cannot start camera: service unavailable")
            return False
        
        try:
            self._cap = cv2.VideoCapture(self._camera_index)
            if not self._cap.isOpened():
                self._last_error = "Could not open camera"
                logger.warning(self._last_error)
                return False
            
            self._is_running = True
            self._is_initialized = True
            
            self._event_bus.publish(Event(
                event_type=EventType.VISUAL_MONITOR_STARTED,
                data={"camera_index": self._camera_index}
            ))
            
            logger.info(f"Camera started (index: {self._camera_index})")
            return True
            
        except Exception as e:
            self._last_error = str(e)
            self._is_available = False
            raise CameraError(
                message=f"Error starting camera: {e}",
                error_code="CAMERA_INIT",
                original_error=e
            )
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def stop(self) -> None:
        was_running = self._is_running
        self._is_running = False
        
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception as e:
                logger.warning(f"Error releasing camera: {e}")
            self._cap = None
        
        if was_running:
            self._event_bus.publish(Event(
                event_type=EventType.VISUAL_MONITOR_STOPPED
            ))
            logger.info("Camera stopped")
    
    @hardware_fallback(hardware_type="camera", default_return=None)
    def capture_frame(self) -> Optional[Any]:
        if not self._is_running or self._cap is None:
            return None
        
        ret, frame = self._cap.read()
        if not ret:
            return None
        return frame
    
    def _detect_face(self, frame: Any) -> Optional[Tuple[int, int, int, int]]:
        if self._face_cascade is None:
            return None
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self._face_cascade.detectMultiScale(
            gray,
            scaleFactor=VisualConfig.FACE_SCALE_FACTOR,
            minNeighbors=VisualConfig.FACE_MIN_NEIGHBORS,
            minSize=VisualConfig.FACE_MIN_SIZE
        )
        
        if len(faces) == 0:
            self._face_detected = False
            return None
        
        main_face = max(faces, key=lambda rect: rect[2] * rect[3])
        x, y, w, h = main_face
        
        self._face_detected = True
        self._face_size = w * h
        
        if self._last_face_position is not None:
            old_x, old_y = self._last_face_position
            movement = np.sqrt((x - old_x) ** 2 + (y - old_y) ** 2)
            self._head_movement = movement / (frame.shape[1] * 0.1)
        else:
            self._head_movement = 0.0
        
        self._last_face_position = (x, y)
        self._face_position = (x, y)
        
        self._calculate_gaze_direction(frame, x, w)
        
        return main_face
    
    def _calculate_gaze_direction(self, frame: Any, face_x: int, face_width: int) -> None:
        center_x = face_x + face_width / 2
        frame_center_x = frame.shape[1] / 2
        deviation = (center_x - frame_center_x) / frame_center_x
        
        if deviation < VisualConfig.GAZE_DEVIATION_LEFT:
            self._gaze_direction = "left"
        elif deviation > VisualConfig.GAZE_DEVIATION_RIGHT:
            self._gaze_direction = "right"
        else:
            self._gaze_direction = "center"
    
    @hardware_fallback(hardware_type="camera", default_return=0.0)
    def analyze_frame(self, frame: Any) -> VisualStatus:
        self._distraction_reasons = []
        
        if frame is None:
            self._face_detected = False
            self._focus_score = 0.0
            self._distraction_reasons.append("No camera feed")
            return self.get_status()
        
        face = self._detect_face(frame)
        
        if not self._face_detected:
            self._focus_score = 0.0
            self._distraction_reasons.append("No face detected")
            return self.get_status()
        
        score = 1.0
        
        if self._gaze_direction != "center":
            score -= FocusThresholds.VISUAL_DISTRACTION_DECAY
            self._distraction_reasons.append(f"Looking {self._gaze_direction}")
        
        if self._head_movement > FocusThresholds.HEAD_MOVEMENT_THRESHOLD:
            penalty = min(0.3, self._head_movement * 0.2)
            score -= penalty
            self._distraction_reasons.append("Head moving too much")
        
        face_area_ratio = self._face_size / (frame.shape[0] * frame.shape[1])
        if face_area_ratio < FocusThresholds.FACE_AREA_RATIO_THRESHOLD:
            score -= 0.2
            self._distraction_reasons.append("Too far from camera")
        
        self._focus_score = max(0.0, min(1.0, score))
        
        status = self.get_status()
        
        self._event_bus.publish(Event(
            event_type=EventType.VISUAL_FOCUS_UPDATED,
            data={
                "focus_score": self._focus_score,
                "face_detected": self._face_detected,
                "gaze_direction": self._gaze_direction,
                "head_movement": self._head_movement,
                "distraction_reasons": self._distraction_reasons.copy()
            }
        ))
        
        return status
    
    def get_status(self) -> VisualStatus:
        return VisualStatus(
            is_active=self._is_running,
            is_available=self._is_available,
            last_error=self._last_error,
            face_detected=self._face_detected,
            gaze_direction=self._gaze_direction,
            head_movement=self._head_movement,
            focus_score=self._focus_score,
            distraction_reasons=self._distraction_reasons.copy()
        )
    
    def shutdown(self) -> None:
        self.stop()
        logger.info("Camera service shutdown complete")


@handle_errors(
    exception_types=(Exception,),
    default_return=VisualStatus(is_available=False),
    publish_event=False,
    log_error=True
)
def create_camera_service(camera_index: Optional[int] = None) -> CameraService:
    service = CameraService(camera_index)
    service.initialize()
    return service
