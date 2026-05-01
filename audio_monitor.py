import numpy as np
import time
import threading
from config import Config

try:
    import pyaudio
    PYAUDIO_AVAILABLE = True
except ImportError:
    PYAUDIO_AVAILABLE = False
    print("Warning: pyaudio not installed. Audio monitoring will be disabled.")


class AudioMonitor:
    def __init__(self):
        self.pyaudio_instance = None
        self.stream = None
        self.is_running = False
        self.is_monitoring = False
        self.lock = threading.Lock()
        self.monitor_thread = None
        
        self.FORMAT = pyaudio.paInt16 if PYAUDIO_AVAILABLE else None
        self.CHANNELS = 1
        self.RATE = 44100
        self.CHUNK = 1024
        
        self.current_volume = 0.0
        self.avg_volume = 0.0
        self.peak_volume = 0.0
        self.noise_level = 0.0
        
        self.volume_history = []
        self.max_history_length = 100
        
        self.noise_threshold = Config.NOISE_THRESHOLD
        self.is_noisy = False
        self.noise_duration = 0.0
        self.last_noise_time = 0
        
        self._calibrated_baseline = None
        self._calibration_samples = []
    
    def start(self):
        if not PYAUDIO_AVAILABLE:
            print("Audio monitoring not available: pyaudio not installed")
            return False
        
        try:
            self.pyaudio_instance = pyaudio.PyAudio()
            
            device_index = self._find_default_input_device()
            if device_index is None:
                print("No input microphone device found")
                return False
            
            self.stream = self.pyaudio_instance.open(
                format=self.FORMAT,
                channels=self.CHANNELS,
                rate=self.RATE,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=self.CHUNK
            )
            
            self.is_running = True
            return True
            
        except Exception as e:
            print(f"Error starting audio monitor: {e}")
            return False
    
    def _find_default_input_device(self):
        if not PYAUDIO_AVAILABLE or self.pyaudio_instance is None:
            return None
        
        try:
            default_device = self.pyaudio_instance.get_default_input_device_info()
            return default_device['index']
        except:
            for i in range(self.pyaudio_instance.get_device_count()):
                device_info = self.pyaudio_instance.get_device_info_by_index(i)
                if device_info.get('maxInputChannels', 0) > 0:
                    return i
            return None
    
    def stop(self):
        self.is_monitoring = False
        self.is_running = False
        
        if self.monitor_thread is not None:
            self.monitor_thread.join(timeout=2.0)
            self.monitor_thread = None
        
        if self.stream is not None:
            try:
                self.stream.stop_stream()
                self.stream.close()
            except:
                pass
            self.stream = None
        
        if self.pyaudio_instance is not None:
            try:
                self.pyaudio_instance.terminate()
            except:
                pass
            self.pyaudio_instance = None
    
    def start_monitoring(self):
        if not self.is_running:
            if not self.start():
                return False
        
        if not self.is_monitoring:
            self.is_monitoring = True
            self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
            self.monitor_thread.start()
        
        return True
    
    def stop_monitoring(self):
        self.is_monitoring = False
        if self.monitor_thread is not None:
            self.monitor_thread.join(timeout=1.0)
    
    def _monitor_loop(self):
        while self.is_monitoring and self.is_running:
            try:
                audio_data = self._read_audio_chunk()
                if audio_data is not None:
                    self._analyze_audio(audio_data)
                time.sleep(0.01)
            except Exception as e:
                print(f"Error in audio monitoring loop: {e}")
                time.sleep(0.1)
    
    def _read_audio_chunk(self):
        if self.stream is None or not self.is_running:
            return None
        
        try:
            data = self.stream.read(self.CHUNK, exception_on_overflow=False)
            audio_np = np.frombuffer(data, dtype=np.int16)
            return audio_np
        except Exception as e:
            return None
    
    def _analyze_audio(self, audio_data):
        if audio_data is None or len(audio_data) == 0:
            return
        
        with self.lock:
            normalized = audio_data.astype(np.float32) / 32768.0
            
            rms = np.sqrt(np.mean(normalized ** 2))
            self.current_volume = rms
            
            self.volume_history.append(rms)
            if len(self.volume_history) > self.max_history_length:
                self.volume_history.pop(0)
            
            if len(self.volume_history) > 0:
                self.avg_volume = np.mean(self.volume_history[-20:])
                self.peak_volume = max(self.volume_history[-50:])
            
            if self._calibrated_baseline is not None:
                if self._calibrated_baseline > 0:
                    self.noise_level = min(1.0, self.current_volume / (self._calibrated_baseline * 3))
                else:
                    self.noise_level = min(1.0, self.current_volume * 10)
            else:
                self.noise_level = min(1.0, self.current_volume * 10)
            
            if self.noise_level > self.noise_threshold:
                self.is_noisy = True
                current_time = time.time()
                if self.last_noise_time > 0:
                    self.noise_duration += current_time - self.last_noise_time
                self.last_noise_time = current_time
            else:
                self.is_noisy = False
                self.last_noise_time = 0
    
    def calibrate(self, duration_seconds=3.0):
        if not self.is_running:
            if not self.start():
                return False
        
        print(f"Calibrating audio baseline for {duration_seconds} seconds...")
        print("Please be quiet during calibration.")
        
        calibration_samples = []
        start_time = time.time()
        
        while time.time() - start_time < duration_seconds:
            audio_data = self._read_audio_chunk()
            if audio_data is not None:
                normalized = audio_data.astype(np.float32) / 32768.0
                rms = np.sqrt(np.mean(normalized ** 2))
                calibration_samples.append(rms)
            time.sleep(0.01)
        
        if len(calibration_samples) > 0:
            self._calibrated_baseline = np.mean(calibration_samples)
            print(f"Calibration complete. Baseline noise: {self._calibrated_baseline:.6f}")
            return True
        else:
            print("Calibration failed: no audio samples collected.")
            return False
    
    def get_status(self):
        with self.lock:
            return {
                "is_monitoring": self.is_monitoring,
                "current_volume": self.current_volume,
                "avg_volume": self.avg_volume,
                "peak_volume": self.peak_volume,
                "noise_level": self.noise_level,
                "is_noisy": self.is_noisy,
                "noise_duration": self.noise_duration,
                "baseline": self._calibrated_baseline,
                "threshold": self.noise_threshold
            }
    
    def get_focus_impact(self):
        if self.is_noisy:
            impact = min(1.0, self.noise_level)
            return impact, ["High environmental noise"]
        else:
            return 0.0, []


if __name__ == "__main__":
    if not PYAUDIO_AVAILABLE:
        print("pyaudio not installed. Cannot run audio monitor test.")
        exit(1)
    
    monitor = AudioMonitor()
    
    if monitor.start():
        print("Audio monitor started.")
        
        if monitor.calibrate(2.0):
            print("Starting real-time monitoring (Ctrl+C to stop)...")
            monitor.start_monitoring()
            
            try:
                while True:
                    status = monitor.get_status()
                    print(f"\rVolume: {status['current_volume']:.4f} | "
                          f"Noise Level: {status['noise_level']:.2f} | "
                          f"Noisy: {status['is_noisy']}", end="")
                    time.sleep(0.1)
            except KeyboardInterrupt:
                print("\nStopping...")
            
            monitor.stop_monitoring()
        else:
            print("Calibration failed.")
        
        monitor.stop()
    else:
        print("Failed to start audio monitor.")
