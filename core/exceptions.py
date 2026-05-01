import functools
import logging
import traceback
from contextlib import contextmanager
from typing import Callable, Any, Type, Tuple, Optional, Dict
from dataclasses import dataclass, field
from datetime import datetime

from .events import Event, EventType, get_event_bus

logger = logging.getLogger(__name__)


class AppError(Exception):
    ERROR_CODES: Dict[str, str] = {
        "UNKNOWN": "E000",
        "CAMERA_INIT": "E101",
        "CAMERA_CAPTURE": "E102",
        "MIC_INIT": "E201",
        "MIC_CAPTURE": "E202",
        "MIC_CALIBRATION": "E203",
        "FILE_IO": "E301",
        "FILE_PERMISSION": "E302",
        "SERVICE_INIT": "E401",
        "SERVICE_UNAVAILABLE": "E402",
        "UI_ERROR": "E501"
    }
    
    def __init__(
        self, 
        message: str, 
        error_code: str = "UNKNOWN",
        original_error: Optional[Exception] = None,
        recoverable: bool = True
    ):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.original_error = original_error
        self.recoverable = recoverable
        self.timestamp = datetime.now()
    
    def to_event_data(self) -> Dict[str, Any]:
        return {
            "message": self.message,
            "error_code": self.error_code,
            "original_error": str(self.original_error) if self.original_error else None,
            "recoverable": self.recoverable,
            "timestamp": self.timestamp.isoformat(),
            "traceback": traceback.format_exc() if self.original_error else None
        }


class HardwareError(AppError):
    def __init__(
        self, 
        message: str, 
        hardware_type: str,
        error_code: str = "UNKNOWN",
        original_error: Optional[Exception] = None,
        recoverable: bool = True
    ):
        super().__init__(message, error_code, original_error, recoverable)
        self.hardware_type = hardware_type


class CameraError(HardwareError):
    def __init__(
        self, 
        message: str, 
        error_code: str = "CAMERA_INIT",
        original_error: Optional[Exception] = None,
        recoverable: bool = True
    ):
        super().__init__(message, "camera", error_code, original_error, recoverable)


class MicrophoneError(HardwareError):
    def __init__(
        self, 
        message: str, 
        error_code: str = "MIC_INIT",
        original_error: Optional[Exception] = None,
        recoverable: bool = True
    ):
        super().__init__(message, "microphone", error_code, original_error, recoverable)


class ServiceUnavailableError(AppError):
    def __init__(
        self, 
        service_name: str,
        message: Optional[str] = None,
        original_error: Optional[Exception] = None,
        recoverable: bool = True
    ):
        msg = message or f"Service '{service_name}' is unavailable"
        super().__init__(msg, "SERVICE_UNAVAILABLE", original_error, recoverable)
        self.service_name = service_name


class GracefulFallback:
    def __init__(self, default_return: Any = None, fallback_message: str = ""):
        self.default_return = default_return
        self.fallback_message = fallback_message
    
    def __call__(self, func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.warning(
                    f"Graceful fallback activated for {func.__name__}: {e}"
                )
                if self.fallback_message:
                    logger.warning(self.fallback_message)
                return self.default_return
        return wrapper


def handle_errors(
    exception_types: Tuple[Type[Exception], ...] = (Exception,),
    default_return: Any = None,
    publish_event: bool = True,
    log_error: bool = True,
    re_raise: bool = False
) -> Callable:
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except exception_types as e:
                error = AppError(
                    message=str(e),
                    original_error=e,
                    recoverable=not re_raise
                )
                
                if log_error:
                    logger.error(
                        f"Error in {func.__name__}: {e}\n{traceback.format_exc()}"
                    )
                
                if publish_event:
                    event_bus = get_event_bus()
                    event_bus.publish(Event(
                        event_type=EventType.ERROR_OCCURRED,
                        data=error.to_event_data()
                    ))
                
                if re_raise:
                    raise
                return default_return
        return wrapper
    return decorator


def hardware_fallback(hardware_type: str, default_return: Any = None) -> Callable:
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error = HardwareError(
                    message=f"Hardware operation failed: {e}",
                    hardware_type=hardware_type,
                    original_error=e,
                    recoverable=True
                )
                logger.warning(f"Hardware fallback for {hardware_type}: {error.message}")
                
                event_bus = get_event_bus()
                event_bus.publish(Event(
                    event_type=EventType.WARNING_RAISED,
                    data={
                        "message": f"{hardware_type.capitalize()} unavailable: {e}",
                        "hardware_type": hardware_type,
                        "fallback_activated": True
                    }
                ))
                
                return default_return
        return wrapper
    return decorator


@contextmanager
def safe_context(
    context_name: str,
    cleanup_callback: Optional[Callable] = None,
    publish_warnings: bool = True
):
    try:
        yield
    except Exception as e:
        logger.error(f"Error in context '{context_name}': {e}\n{traceback.format_exc()}")
        
        if publish_warnings:
            event_bus = get_event_bus()
            event_bus.publish(Event(
                event_type=EventType.WARNING_RAISED,
                data={
                    "message": f"Context '{context_name}' encountered error: {e}",
                    "context_name": context_name
                }
            ))
    finally:
        if cleanup_callback:
            try:
                cleanup_callback()
            except Exception as e:
                logger.warning(f"Cleanup failed for '{context_name}': {e}")


@contextmanager
def hardware_context(
    hardware_type: str,
    cleanup_callback: Optional[Callable] = None,
    mark_unavailable: Optional[Callable] = None
):
    try:
        yield
    except Exception as e:
        logger.warning(f"Hardware error ({hardware_type}): {e}")
        
        if mark_unavailable:
            mark_unavailable()
        
        event_bus = get_event_bus()
        event_bus.publish(Event(
            event_type=EventType.WARNING_RAISED,
            data={
                "message": f"{hardware_type.capitalize()} error: {e}",
                "hardware_type": hardware_type,
                "action": "Marked as unavailable"
            }
        ))
    finally:
        if cleanup_callback:
            try:
                cleanup_callback()
            except Exception as e:
                logger.warning(f"Hardware cleanup failed ({hardware_type}): {e}")


class ExceptionHandler:
    def __init__(self):
        self._handlers: Dict[Type[Exception], Callable] = {}
        self._default_handler = None
    
    def register(self, exception_type: Type[Exception], handler: Callable):
        self._handlers[exception_type] = handler
    
    def set_default(self, handler: Callable):
        self._default_handler = handler
    
    def handle(self, exception: Exception) -> Any:
        handler = self._handlers.get(type(exception), self._default_handler)
        if handler:
            return handler(exception)
        
        logger.error(f"Unhandled exception: {exception}\n{traceback.format_exc()}")
        return None


exception_handler = ExceptionHandler()


def register_global_exception_handlers():
    def handle_app_error(e: AppError):
        event_bus = get_event_bus()
        event_bus.publish(Event(
            event_type=EventType.ERROR_OCCURRED,
            data=e.to_event_data()
        ))
        return e.recoverable
    
    def handle_hardware_error(e: HardwareError):
        logger.warning(f"Hardware error ({e.hardware_type}): {e.message}")
        event_bus = get_event_bus()
        event_bus.publish(Event(
            event_type=EventType.WARNING_RAISED,
            data={
                "message": f"{e.hardware_type.capitalize()} error: {e.message}",
                "hardware_type": e.hardware_type
            }
        ))
        return e.recoverable
    
    exception_handler.register(AppError, handle_app_error)
    exception_handler.register(HardwareError, handle_hardware_error)
    exception_handler.register(CameraError, handle_hardware_error)
    exception_handler.register(MicrophoneError, handle_hardware_error)
