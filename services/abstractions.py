from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
import threading

from core.events import VisualStatus, AudioStatus, FocusSample
from core import IService


class ICameraService(IService, ABC):
    @property
    @abstractmethod
    def is_running(self) -> bool:
        pass
    
    @property
    @abstractmethod
    def is_available(self) -> bool:
        pass
    
    @abstractmethod
    def start(self) -> bool:
        pass
    
    @abstractmethod
    def stop(self) -> None:
        pass
    
    @abstractmethod
    def capture_frame(self):
        pass
    
    @abstractmethod
    def get_status(self) -> VisualStatus:
        pass
    
    @abstractmethod
    def analyze_frame(self, frame) -> VisualStatus:
        pass


class IAudioService(IService, ABC):
    @property
    @abstractmethod
    def is_running(self) -> bool:
        pass
    
    @property
    @abstractmethod
    def is_available(self) -> bool:
        pass
    
    @property
    @abstractmethod
    def is_calibrated(self) -> bool:
        pass
    
    @abstractmethod
    def start(self) -> bool:
        pass
    
    @abstractmethod
    def stop(self) -> None:
        pass
    
    @abstractmethod
    def start_monitoring(self) -> bool:
        pass
    
    @abstractmethod
    def stop_monitoring(self) -> None:
        pass
    
    @abstractmethod
    def calibrate(self, duration_seconds: float = 3.0) -> bool:
        pass
    
    @abstractmethod
    def get_status(self) -> AudioStatus:
        pass
    
    @abstractmethod
    def get_focus_impact(self) -> tuple:
        pass


class IMonitorCoordinator(IService, ABC):
    @property
    @abstractmethod
    def is_monitoring(self) -> bool:
        pass
    
    @abstractmethod
    def start_monitoring(self) -> bool:
        pass
    
    @abstractmethod
    def stop_monitoring(self) -> None:
        pass
    
    @abstractmethod
    def get_combined_status(self) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def calculate_overall_focus(self) -> float:
        pass
    
    @abstractmethod
    def get_distraction_reasons(self) -> List[str]:
        pass
