import tkinter as tk
import threading
import time
import logging
from typing import Optional, List, Callable, Any
from dataclasses import dataclass

from core import (
    IService, Event, EventType, get_event_bus,
    ShieldLevels, WindowDimensions, ColorPalette, UIConstants,
    handle_errors, FocusThresholds
)

logger = logging.getLogger(__name__)


@dataclass
class ShieldStatus:
    is_active: bool = False
    shield_level: int = ShieldLevels.LEVEL_NONE
    has_overlay: bool = False
    has_notification: bool = False


class IShieldService(IService):
    @property
    def is_active(self) -> bool:
        pass
    
    @property
    def shield_level(self) -> int:
        pass
    
    def activate(self, level: int, reasons: Optional[List[str]] = None) -> None:
        pass
    
    def deactivate(self) -> None:
        pass
    
    def update_based_on_focus(
        self, 
        focus_score: float, 
        visual_reasons: List[str],
        audio_reasons: List[str]
    ) -> None:
        pass
    
    def get_status(self) -> ShieldStatus:
        pass


class ShieldService(IShieldService):
    def __init__(self, root: Optional[tk.Tk] = None):
        self._root = root
        self._is_active = False
        self._shield_level = ShieldLevels.LEVEL_NONE
        self._is_initialized = False
        
        self._blur_window: Optional[tk.Toplevel] = None
        self._notification_window: Optional[tk.Toplevel] = None
        self._last_notification_time = 0.0
        self._lock = threading.Lock()
        
        self._event_bus = get_event_bus()
    
    @property
    def is_active(self) -> bool:
        return self._is_active
    
    @property
    def shield_level(self) -> int:
        return self._shield_level
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    def set_root(self, root: tk.Tk) -> None:
        self._root = root
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        self._is_initialized = True
        logger.info("Shield service initialized")
        return True
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def activate(self, level: int, reasons: Optional[List[str]] = None) -> None:
        with self._lock:
            if not self._is_active or self._shield_level < level:
                self._is_active = True
                self._shield_level = level
                
                self._apply_shield(level, reasons or [])
                
                self._event_bus.publish(Event(
                    event_type=EventType.SHIELD_ACTIVATED,
                    data={
                        "level": level,
                        "reasons": reasons or []
                    }
                ))
                
                logger.info(f"Shield activated at level {level}")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def deactivate(self) -> None:
        with self._lock:
            if self._is_active:
                was_level = self._shield_level
                self._is_active = False
                self._shield_level = ShieldLevels.LEVEL_NONE
                
                self._remove_shield()
                
                self._event_bus.publish(Event(
                    event_type=EventType.SHIELD_DEACTIVATED,
                    data={"previous_level": was_level}
                ))
                
                logger.info("Shield deactivated")
    
    def _apply_shield(self, level: int, reasons: List[str]) -> None:
        if level >= ShieldLevels.LEVEL_NOTIFICATION:
            self._show_overlay(level)
        
        if level >= ShieldLevels.LEVEL_OVERLAY:
            self._show_notification(reasons)
    
    def _remove_shield(self) -> None:
        self._hide_overlay()
        self._hide_notification()
    
    def _show_overlay(self, level: int) -> None:
        if self._root is None:
            logger.warning("No root window for overlay")
            return
        
        if self._blur_window is not None:
            return
        
        try:
            self._blur_window = tk.Toplevel(self._root)
            self._blur_window.attributes('-topmost', True)
            self._blur_window.overrideredirect(True)
            self._blur_window.attributes('-alpha', ShieldLevels.OVERLAY_ALPHA)
            
            screen_width = self._blur_window.winfo_screenwidth()
            screen_height = self._blur_window.winfo_screenheight()
            self._blur_window.geometry(f"{screen_width}x{screen_height}+0+0")
            
            canvas = tk.Canvas(
                self._blur_window, 
                width=screen_width, 
                height=screen_height,
                bg='black', 
                highlightthickness=0
            )
            canvas.pack(fill=tk.BOTH, expand=True)
            
            alpha_intensity = 180 if level >= ShieldLevels.LEVEL_OVERLAY else 120
            canvas.configure(bg=f'#{alpha_intensity:02x}{alpha_intensity:02x}{alpha_intensity:02x}')
            
            center_x = screen_width // 2
            center_y = screen_height // 2
            
            canvas.create_text(
                center_x, center_y - 50,
                text="⚠️ 检测到分心",
                font=("Arial", WindowDimensions.TIMER_FONT_SIZE_LARGE, "bold"),
                fill=ColorPalette.FOCUS_LOW
            )
            
            canvas.create_text(
                center_x, center_y + 10,
                text="请回到工作状态",
                font=("Arial", 24),
                fill=ColorPalette.TEXT_PRIMARY
            )
            
            canvas.create_text(
                center_x, center_y + 80,
                text="点击任意位置或按ESC继续",
                font=("Arial", WindowDimensions.LABEL_FONT_SIZE + 7),
                fill=ColorPalette.TEXT_SECONDARY
            )
            
            self._blur_window.bind('<Button-1>', lambda e: self._on_overlay_click())
            self._blur_window.bind('<Key>', lambda e: self._on_key_press(e))
            self._blur_window.focus_set()
            
            self._blur_window.update()
            
        except Exception as e:
            logger.error(f"Failed to show overlay: {e}")
            self._hide_overlay()
    
    def _hide_overlay(self) -> None:
        if self._blur_window is not None:
            try:
                self._blur_window.destroy()
            except Exception:
                pass
            self._blur_window = None
    
    def _show_notification(self, reasons: List[str]) -> None:
        current_time = time.time()
        cooldown_remaining = current_time - self._last_notification_time
        
        if cooldown_remaining < ShieldLevels.NOTIFICATION_COOLDOWN_SECONDS:
            return
        
        self._last_notification_time = current_time
        
        if self._root is None:
            logger.warning("No root window for notification")
            return
        
        try:
            self._hide_notification()
            
            self._notification_window = tk.Toplevel(self._root)
            self._notification_window.attributes('-topmost', True)
            self._notification_window.overrideredirect(True)
            self._notification_window.attributes('-alpha', ShieldLevels.NOTIFICATION_ALPHA)
            
            screen_width = self._notification_window.winfo_screenwidth()
            window_width = WindowDimensions.NOTIFICATION_WIDTH
            window_height = WindowDimensions.NOTIFICATION_HEIGHT
            x_position = screen_width - window_width - WindowDimensions.NOTIFICATION_MARGIN
            y_position = WindowDimensions.NOTIFICATION_MARGIN
            
            self._notification_window.geometry(
                f"{window_width}x{window_height}+{x_position}+{y_position}"
            )
            
            self._notification_window.configure(bg=ColorPalette.BG_PRIMARY)
            
            title = tk.Label(
                self._notification_window,
                text="⚠️ 专注力提醒",
                font=("Arial", 16, "bold"),
                bg=ColorPalette.BG_PRIMARY,
                fg=ColorPalette.TEXT_PRIMARY
            )
            title.pack(pady=10)
            
            reason_text = ", ".join(reasons) if reasons else "检测到分心"
            message = tk.Label(
                self._notification_window,
                text=reason_text,
                font=("Arial", WindowDimensions.STATUS_FONT_SIZE + 2),
                bg=ColorPalette.BG_PRIMARY,
                fg=ColorPalette.TEXT_PRIMARY,
                wraplength=350
            )
            message.pack(pady=5)
            
            dismiss_btn = tk.Button(
                self._notification_window,
                text="我知道了",
                command=self._hide_notification,
                bg=ColorPalette.BG_ACCENT,
                fg=ColorPalette.TEXT_PRIMARY,
                relief=tk.FLAT,
                cursor='hand2'
            )
            dismiss_btn.pack(pady=10)
            
            self._notification_window.after(5000, self._hide_notification)
            self._notification_window.update()
            
        except Exception as e:
            logger.error(f"Failed to show notification: {e}")
            self._hide_notification()
    
    def _hide_notification(self) -> None:
        if self._notification_window is not None:
            try:
                self._notification_window.destroy()
            except Exception:
                pass
            self._notification_window = None
    
    def _on_overlay_click(self) -> None:
        self.deactivate()
    
    def _on_key_press(self, event: Any) -> None:
        if event.keysym == 'Escape':
            self.deactivate()
    
    def update_based_on_focus(
        self, 
        focus_score: float, 
        visual_reasons: List[str],
        audio_reasons: List[str]
    ) -> None:
        all_reasons = visual_reasons + audio_reasons
        
        if focus_score < FocusThresholds.FOCUS_CRITICAL:
            self.activate(level=ShieldLevels.LEVEL_OVERLAY, reasons=all_reasons)
        elif focus_score < ShieldLevels.SHIELD_TRIGGER_LOW:
            self.activate(level=ShieldLevels.LEVEL_NOTIFICATION, reasons=all_reasons)
        elif self._is_active:
            self.deactivate()
    
    def get_status(self) -> ShieldStatus:
        return ShieldStatus(
            is_active=self._is_active,
            shield_level=self._shield_level,
            has_overlay=self._blur_window is not None,
            has_notification=self._notification_window is not None
        )
    
    def shutdown(self) -> None:
        self.deactivate()
        logger.info("Shield service shutdown complete")


def create_shield_service(root: Optional[tk.Tk] = None) -> ShieldService:
    service = ShieldService(root)
    service.initialize()
    return service
