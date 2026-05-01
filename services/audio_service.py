import numpy as np
import time
import threading
import logging
from typing import Optional, Tuple, List, Any

from core import (
    IService, AudioStatus, Event, EventType, get_event_bus,
    AudioConfig, NoiseThresholds, TimingIntervals,
    MicrophoneError, handle_errors, hardware_fallback
)
from services.abstractions import IAudioService

logger = logging.getLogger(__name__)

try:
    import pyaudio
    PYAUDIO_AVAILABLE = True
except ImportError:
    PYAUDIO_AVAILABLE = False
    logger.warning("pyaudio not installed. Audio monitoring will be disabled.")


class AudioService(IAudioService):
    def __init__(self):
        self._pyaudio_instance: Optional[Any] = None
        self._stream: Optional[Any] = None
        self._is_running = False
        self._is_monitoring = False
        self._is_initialized = False
        self._is_available = PYAUDIO_AVAILABLE
        self._last_error: Optional[str] = None
        self._is_calibrated = False
        
        self._lock = threading.Lock()
        self._monitor_thread: Optional[threading.Thread] = None
        
        if PYAUDIO_AVAILABLE:
            self._format = pyaudio.paInt16
        else:
            self._format = None
        self._channels = AudioConfig.CHANNELS
        self._rate = AudioConfig.RATE
        self._chunk = AudioConfig.CHUNK
        
        self._current_volume = 0.0
        self._avg_volume = 0.0
        self._peak_volume = 0.0
        self._noise_level = 0.0
        
        self._volume_history: List[float] = []
        self._max_history_length = TimingIntervals.VOLUME_HISTORY_MAX_LENGTH
        
        self._noise_threshold = NoiseThresholds.NOISE_MEDIUM
        self._is_noisy = False
        self._noise_duration = 0.0
        self._last_noise_time = 0.0
        
        self._calibrated_baseline: Optional[float] = None
        self._calibration_samples: List[float] = []
        
        self._event_bus = get_event_bus()
    
    @property
    def is_running(self) -> bool:
        return self._is_running
    
    @property
    def is_monitoring(self) -> bool:
        return self._is_monitoring
    
    @property
    def is_available(self) -> bool:
        return self._is_available
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    @property
    def is_calibrated(self) -> bool:
        return self._is_calibrated
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        if not PYAUDIO_AVAILABLE:
            logger.warning("Audio service unavailable: pyaudio not installed")
            self._is_available = False
            return False
        
        self._is_initialized = True
        logger.info("Audio service initialized")
        return True
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def start(self) -> bool:
        if not self._is_available:
            logger.warning("Cannot start audio: service unavailable")
            return False
        
        if not PYAUDIO_AVAILABLE:
            logger.warning("Audio monitoring not available: pyaudio not installed")
            return False
        
        try:
            self._pyaudio_instance = pyaudio.PyAudio()
            
            device_index = self._find_default_input_device()
            if device_index is None:
                self._last_error = "No input microphone device found"
                logger.warning(self._last_error)
                return False
            
            self._stream = self._pyaudio_instance.open(
                format=self._format,
                channels=self._channels,
                rate=self._rate,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=self._chunk
            )
            
            self._is_running = True
            self._is_initialized = True
            
            self._event_bus.publish(Event(
                event_type=EventType.AUDIO_MONITOR_STARTED,
                data={"device_index": device_index}
            ))
            
            logger.info(f"Audio started (device: {device_index})")
            return True
            
        except Exception as e:
            self._last_error = str(e)
            self._is_available = False
            raise MicrophoneError(
                message=f"Error starting audio: {e}",
                error_code="MIC_INIT",
                original_error=e
            )
    
    def _find_default_input_device(self) -> Optional[int]:
        if not PYAUDIO_AVAILABLE or self._pyaudio_instance is None:
            return None
        
        try:
            default_device = self._pyaudio_instance.get_default_input_device_info()
            return int(default_device['index'])
        except Exception:
            try:
                for i in range(self._pyaudio_instance.get_device_count()):
                    device_info = self._pyaudio_instance.get_device_info_by_index(i)
                    if device_info.get('maxInputChannels', 0) > 0:
                        return i
            except Exception:
                pass
            return None
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def stop(self) -> None:
        was_monitoring = self._is_monitoring
        was_running = self._is_running
        
        self._is_monitoring = False
        self._is_running = False
        
        if self._monitor_thread is not None:
            try:
                self._monitor_thread.join(timeout=2.0)
            except Exception:
                pass
            self._monitor_thread = None
        
        if self._stream is not None:
            try:
                if self._stream.is_active():
                    self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        
        if self._pyaudio_instance is not None:
            try:
                self._pyaudio_instance.terminate()
            except Exception:
                pass
            self._pyaudio_instance = None
        
        if was_running:
            self._event_bus.publish(Event(
                event_type=EventType.AUDIO_MONITOR_STOPPED
            ))
            logger.info("Audio service stopped")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def start_monitoring(self) -> bool:
        if not self._is_available:
            return False
        
        if not self._is_running:
            if not self.start():
                return False
        
        if not self._is_monitoring:
            self._is_monitoring = True
            self._monitor_thread = threading.Thread(
                target=self._monitor_loop, 
                daemon=True,
                name="AudioMonitorThread"
            )
            self._monitor_thread.start()
            logger.info("Audio monitoring started")
        
        return True
    
    def stop_monitoring(self) -> None:
        was_monitoring = self._is_monitoring
        self._is_monitoring = False
        
        if self._monitor_thread is not None:
            try:
                self._monitor_thread.join(timeout=1.0)
            except Exception:
                pass
        
        if was_monitoring:
            logger.info("Audio monitoring stopped")
    
    def _monitor_loop(self) -> None:
        while self._is_monitoring and self._is_running:
            try:
                audio_data = self._read_audio_chunk()
                if audio_data is not None:
                    self._analyze_audio(audio_data)
                time.sleep(0.01)
            except Exception as e:
                logger.warning(f"Error in audio monitoring loop: {e}")
                time.sleep(0.1)
    
    @hardware_fallback(hardware_type="microphone", default_return=None)
    def _read_audio_chunk(self) -> Optional[np.ndarray]:
        if self._stream is None or not self._is_running:
            return None
        
        try:
            data = self._stream.read(self._chunk, exception_on_overflow=False)
            audio_np = np.frombuffer(data, dtype=np.int16)
            return audio_np
        except Exception:
            return None
    
    def _analyze_audio(self, audio_data: np.ndarray) -> None:
        if audio_data is None or len(audio_data) == 0:
            return
        
        with self._lock:
            normalized = audio_data.astype(np.float32) / 32768.0
            
            rms = np.sqrt(np.mean(normalized ** 2))
            self._current_volume = float(rms)
            
            self._volume_history.append(self._current_volume)
            if len(self._volume_history) > self._max_history_length:
                self._volume_history.pop(0)
            
            if len(self._volume_history) > 0:
                self._avg_volume = float(np.mean(self._volume_history[-20:]))
                self._peak_volume = float(max(self._volume_history[-50:]))
            
            if self._calibrated_baseline is not None and self._calibrated_baseline > 0:
                self._noise_level = min(1.0, self._current_volume / (self._calibrated_baseline * 3))
            else:
                self._noise_level = min(1.0, self._current_volume * 10)
            
            was_noisy = self._is_noisy
            self._is_noisy = self._noise_level > self._noise_threshold
            
            if self._is_noisy:
                current_time = time.time()
                if self._last_noise_time > 0:
                    self._noise_duration += current_time - self._last_noise_time
                self._last_noise_time = current_time
            else:
                self._last_noise_time = 0.0
            
            if self._is_noisy != was_noisy:
                self._event_bus.publish(Event(
                    event_type=EventType.NOISE_LEVEL_UPDATED,
                    data={
                        "noise_level": self._noise_level,
                        "is_noisy": self._is_noisy,
                        "current_volume": self._current_volume
                    }
                ))
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def calibrate(self, duration_seconds: float = 3.0) -> bool:
        if not self._is_available:
            return False
        
        if not self._is_running:
            if not self.start():
                return False
        
        self._event_bus.publish(Event(
            event_type=EventType.AUDIO_CALIBRATION_STARTED,
            data={"duration": duration_seconds}
        ))
        
        logger.info(f"Calibrating audio baseline for {duration_seconds} seconds...")
        
        calibration_samples = []
        start_time = time.time()
        
        while time.time() - start_time < duration_seconds:
            audio_data = self._read_audio_chunk()
            if audio_data is not None:
                normalized = audio_data.astype(np.float32) / 32768.0
                rms = np.sqrt(np.mean(normalized ** 2))
                calibration_samples.append(float(rms))
            time.sleep(0.01)
        
        if len(calibration_samples) > 0:
            self._calibrated_baseline = float(np.mean(calibration_samples))
            self._is_calibrated = True
            
            self._event_bus.publish(Event(
                event_type=EventType.AUDIO_CALIBRATION_COMPLETED,
                data={
                    "baseline": self._calibrated_baseline,
                    "success": True
                }
            ))
            
            logger.info(f"Calibration complete. Baseline noise: {self._calibrated_baseline:.6f}")
            return True
        else:
            self._event_bus.publish(Event(
                event_type=EventType.AUDIO_CALIBRATION_COMPLETED,
                data={
                    "baseline": None,
                    "success": False,
                    "reason": "No audio samples collected"
                }
            ))
            
            logger.warning("Calibration failed: no audio samples collected.")
            return False
    
    def get_status(self) -> AudioStatus:
        with self._lock:
            return AudioStatus(
                is_active=self._is_monitoring,
                is_available=self._is_available,
                last_error=self._last_error,
                current_volume=self._current_volume,
                avg_volume=self._avg_volume,
                peak_volume=self._peak_volume,
                noise_level=self._noise_level,
                is_noisy=self._is_noisy,
                noise_duration=self._noise_duration,
                baseline=self._calibrated_baseline,
                is_calibrated=self._is_calibrated
            )
    
    def get_focus_impact(self) -> Tuple[float, List[str]]:
        with self._lock:
            if self._is_noisy:
                impact = min(1.0, self._noise_level)
                return impact, ["High environmental noise"]
            else:
                return 0.0, []
    
    def shutdown(self) -> None:
        self.stop()
        logger.info("Audio service shutdown complete")


@handle_errors(
    exception_types=(Exception,),
    default_return=None,
    publish_event=False,
    log_error=True
)
def create_audio_service() -> Optional[AudioService]:
    if not PYAUDIO_AVAILABLE:
        logger.warning("Cannot create audio service: pyaudio not available")
        return None
    
    service = AudioService()
    service.initialize()
    return service
