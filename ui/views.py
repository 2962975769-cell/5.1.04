import tkinter as tk
from tkinter import ttk
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass

from core import (
    WindowDimensions, ColorPalette, UIConstants,
    DurationConstraints, FocusThresholds,
    SessionType, SessionState
)
from .viewmodels import TimerState, MonitorDisplayState

logger = __import__('logging').getLogger(__name__)


@dataclass
class UIComponents:
    timer_label: Optional[tk.Label] = None
    session_label: Optional[tk.Label] = None
    
    visual_score_var: Optional[tk.StringVar] = None
    noise_level_var: Optional[tk.StringVar] = None
    overall_focus_var: Optional[tk.StringVar] = None
    distraction_count_var: Optional[tk.StringVar] = None
    
    start_btn: Optional[ttk.Button] = None
    break_btn: Optional[ttk.Button] = None
    pause_btn: Optional[ttk.Button] = None
    reset_btn: Optional[ttk.Button] = None
    
    work_duration_var: Optional[tk.StringVar] = None
    break_duration_var: Optional[tk.StringVar] = None
    
    enable_visual_var: Optional[tk.BooleanVar] = None
    enable_audio_var: Optional[tk.BooleanVar] = None
    enable_shield_var: Optional[tk.BooleanVar] = None
    
    status_text: Optional[tk.Text] = None
    flow_label: Optional[tk.Label] = None


class MainView:
    def __init__(self, root: tk.Tk):
        self._root = root
        self._components = UIComponents()
        
        self._callbacks: Dict[str, List[Callable]] = {
            'start_work': [],
            'start_break': [],
            'toggle_pause': [],
            'reset': [],
            'calibrate_audio': [],
            'show_stats': [],
            'generate_report': [],
            'setting_changed': []
        }
        
        self._setup_window()
        self._create_ui()
    
    def _setup_window(self) -> None:
        self._root.title(UIConstants.WINDOW_TITLE)
        self._root.geometry(
            f"{WindowDimensions.MAIN_WIDTH}x{WindowDimensions.MAIN_HEIGHT}"
        )
        self._root.resizable(True, True)
        
        style = ttk.Style()
        style.theme_use('clam')
    
    def _create_ui(self) -> None:
        main_frame = ttk.Frame(self._root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        self._create_timer_section(main_frame)
        self._create_monitor_section(main_frame)
        self._create_settings_section(main_frame)
    
    def _create_timer_section(self, parent: ttk.Frame) -> None:
        timer_frame = ttk.LabelFrame(parent, text="计时器", padding="10")
        timer_frame.pack(fill=tk.X, pady=5)
        
        self._components.timer_label = ttk.Label(
            timer_frame, 
            text="25:00", 
            font=("Arial", WindowDimensions.TIMER_FONT_SIZE_LARGE, "bold")
        )
        self._components.timer_label.pack(pady=10)
        
        self._components.session_label = ttk.Label(
            timer_frame, 
            text=UIConstants.LABEL_READY, 
            font=("Arial", WindowDimensions.TIMER_FONT_SIZE_SMALL)
        )
        self._components.session_label.pack(pady=5)
        
        btn_frame = ttk.Frame(timer_frame)
        btn_frame.pack(pady=10)
        
        self._components.start_btn = ttk.Button(
            btn_frame, 
            text=UIConstants.BTN_START_WORK,
            command=self._on_start_work,
            width=15
        )
        self._components.start_btn.pack(side=tk.LEFT, padx=5)
        
        self._components.break_btn = ttk.Button(
            btn_frame, 
            text=UIConstants.BTN_START_BREAK,
            command=self._on_start_break,
            width=15
        )
        self._components.break_btn.pack(side=tk.LEFT, padx=5)
        
        self._components.pause_btn = ttk.Button(
            btn_frame, 
            text=UIConstants.BTN_PAUSE,
            command=self._on_toggle_pause,
            width=15,
            state=tk.DISABLED
        )
        self._components.pause_btn.pack(side=tk.LEFT, padx=5)
        
        self._components.reset_btn = ttk.Button(
            btn_frame, 
            text=UIConstants.BTN_RESET,
            command=self._on_reset,
            width=15
        )
        self._components.reset_btn.pack(side=tk.LEFT, padx=5)
    
    def _create_monitor_section(self, parent: ttk.Frame) -> None:
        monitor_frame = ttk.LabelFrame(parent, text="实时监测", padding="10")
        monitor_frame.pack(fill=tk.X, pady=5)
        
        status_grid = ttk.Frame(monitor_frame)
        status_grid.pack(fill=tk.X)
        
        ttk.Label(status_grid, text="视觉专注度:").grid(
            row=0, column=0, sticky=tk.W, padx=5, pady=3
        )
        self._components.visual_score_var = tk.StringVar(value="1.00")
        self._components.visual_score_label = ttk.Label(
            status_grid, 
            textvariable=self._components.visual_score_var,
            font=("Arial", WindowDimensions.STATUS_FONT_SIZE, "bold")
        )
        self._components.visual_score_label.grid(row=0, column=1, sticky=tk.W, padx=5)
        
        ttk.Label(status_grid, text="噪音级别:").grid(
            row=0, column=2, sticky=tk.W, padx=5, pady=3
        )
        self._components.noise_level_var = tk.StringVar(value="0.00")
        self._components.noise_level_label = ttk.Label(
            status_grid, 
            textvariable=self._components.noise_level_var,
            font=("Arial", WindowDimensions.STATUS_FONT_SIZE, "bold")
        )
        self._components.noise_level_label.grid(row=0, column=3, sticky=tk.W, padx=5)
        
        ttk.Label(status_grid, text="综合专注度:").grid(
            row=1, column=0, sticky=tk.W, padx=5, pady=3
        )
        self._components.overall_focus_var = tk.StringVar(value="1.00")
        self._components.overall_focus_label = ttk.Label(
            status_grid, 
            textvariable=self._components.overall_focus_var,
            font=("Arial", 12, "bold")
        )
        self._components.overall_focus_label.grid(row=1, column=1, sticky=tk.W, padx=5)
        
        ttk.Label(status_grid, text="分心次数:").grid(
            row=1, column=2, sticky=tk.W, padx=5, pady=3
        )
        self._components.distraction_count_var = tk.StringVar(value="0")
        self._components.distraction_count_label = ttk.Label(
            status_grid, 
            textvariable=self._components.distraction_count_var,
            font=("Arial", WindowDimensions.STATUS_FONT_SIZE, "bold")
        )
        self._components.distraction_count_label.grid(row=1, column=3, sticky=tk.W, padx=5)
        
        self._components.status_text = tk.Text(
            monitor_frame, 
            height=3, 
            state=tk.DISABLED,
            font=("Arial", WindowDimensions.STATUS_FONT_SIZE)
        )
        self._components.status_text.pack(fill=tk.X, pady=5)
    
    def _create_settings_section(self, parent: ttk.Frame) -> None:
        settings_frame = ttk.LabelFrame(parent, text="设置与状态", padding="10")
        settings_frame.pack(fill=tk.X, pady=5)
        
        settings_grid = ttk.Frame(settings_frame)
        settings_grid.pack(fill=tk.X)
        
        ttk.Label(settings_grid, text="工作时长:").grid(
            row=0, column=0, sticky=tk.W, padx=5, pady=3
        )
        self._components.work_duration_var = tk.StringVar(
            value=str(DurationConstraints.DEFAULT_WORK_MINUTES)
        )
        work_spin = ttk.Spinbox(
            settings_grid, 
            from_=DurationConstraints.MIN_WORK_MINUTES, 
            to=DurationConstraints.MAX_WORK_MINUTES,
            textvariable=self._components.work_duration_var,
            width=10,
            command=lambda: self._on_setting_changed('work_duration')
        )
        work_spin.grid(row=0, column=1, sticky=tk.W, padx=5)
        work_spin.bind('<FocusOut>', lambda e: self._on_setting_changed('work_duration'))
        ttk.Label(settings_grid, text="分钟").grid(
            row=0, column=2, sticky=tk.W, padx=2
        )
        
        ttk.Label(settings_grid, text="休息时长:").grid(
            row=0, column=3, sticky=tk.W, padx=15, pady=3
        )
        self._components.break_duration_var = tk.StringVar(
            value=str(DurationConstraints.DEFAULT_BREAK_MINUTES)
        )
        break_spin = ttk.Spinbox(
            settings_grid, 
            from_=DurationConstraints.MIN_BREAK_MINUTES, 
            to=DurationConstraints.MAX_BREAK_MINUTES,
            textvariable=self._components.break_duration_var,
            width=10,
            command=lambda: self._on_setting_changed('break_duration')
        )
        break_spin.grid(row=0, column=4, sticky=tk.W, padx=5)
        break_spin.bind('<FocusOut>', lambda e: self._on_setting_changed('break_duration'))
        ttk.Label(settings_grid, text="分钟").grid(
            row=0, column=5, sticky=tk.W, padx=2
        )
        
        self._components.enable_visual_var = tk.BooleanVar(value=True)
        self._components.enable_visual_check = ttk.Checkbutton(
            settings_grid, 
            text="启用视觉监测",
            variable=self._components.enable_visual_var,
            command=lambda: self._on_setting_changed('visual_monitor')
        )
        self._components.enable_visual_check.grid(
            row=1, column=0, columnspan=2, sticky=tk.W, padx=5, pady=5
        )
        
        self._components.enable_audio_var = tk.BooleanVar(value=True)
        self._components.enable_audio_check = ttk.Checkbutton(
            settings_grid, 
            text="启用音频监测",
            variable=self._components.enable_audio_var,
            command=lambda: self._on_setting_changed('audio_monitor')
        )
        self._components.enable_audio_check.grid(
            row=1, column=2, columnspan=2, sticky=tk.W, padx=5, pady=5
        )
        
        self._components.enable_shield_var = tk.BooleanVar(value=True)
        self._components.enable_shield_check = ttk.Checkbutton(
            settings_grid, 
            text="启用干扰屏蔽",
            variable=self._components.enable_shield_var,
            command=lambda: self._on_setting_changed('interference_shield')
        )
        self._components.enable_shield_check.grid(
            row=1, column=4, columnspan=2, sticky=tk.W, padx=5, pady=5
        )
        
        action_frame = ttk.Frame(settings_grid)
        action_frame.grid(row=2, column=0, columnspan=6, sticky=tk.W, pady=5)
        
        self._calibrate_btn = ttk.Button(
            action_frame, 
            text="校准麦克风",
            command=self._on_calibrate_audio,
            width=15
        )
        self._calibrate_btn.pack(side=tk.LEFT, padx=5)
        
        self._stats_btn = ttk.Button(
            action_frame, 
            text="查看统计",
            command=self._on_show_stats,
            width=15
        )
        self._stats_btn.pack(side=tk.LEFT, padx=5)
        
        self._report_btn = ttk.Button(
            action_frame, 
            text="生成报告",
            command=self._on_generate_report,
            width=15
        )
        self._report_btn.pack(side=tk.LEFT, padx=5)
        
        self._components.flow_label = ttk.Label(
            settings_frame, 
            text="",
            font=("Arial", WindowDimensions.LABEL_FONT_SIZE),
            foreground=ColorPalette.TEXT_HIGHLIGHT
        )
        self._components.flow_label.pack(anchor=tk.W, pady=5)
    
    def bind_callback(self, event_name: str, callback: Callable) -> None:
        if event_name in self._callbacks:
            self._callbacks[event_name].append(callback)
    
    def _notify_callbacks(self, event_name: str, *args, **kwargs) -> None:
        if event_name in self._callbacks:
            for callback in self._callbacks[event_name]:
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    logger.error(f"Error in view callback for {event_name}: {e}")
    
    def _on_start_work(self) -> None:
        self._notify_callbacks('start_work')
    
    def _on_start_break(self) -> None:
        self._notify_callbacks('start_break')
    
    def _on_toggle_pause(self) -> None:
        self._notify_callbacks('toggle_pause')
    
    def _on_reset(self) -> None:
        self._notify_callbacks('reset')
    
    def _on_calibrate_audio(self) -> None:
        self._notify_callbacks('calibrate_audio')
    
    def _on_show_stats(self) -> None:
        self._notify_callbacks('show_stats')
    
    def _on_generate_report(self) -> None:
        self._notify_callbacks('generate_report')
    
    def _on_setting_changed(self, setting_type: str) -> None:
        self._notify_callbacks('setting_changed', setting_type)
    
    def update_timer_display(self, state: TimerState) -> None:
        minutes = state.remaining_seconds // 60
        seconds = state.remaining_seconds % 60
        
        if self._components.timer_label:
            self._components.timer_label.config(text=f"{minutes:02d}:{seconds:02d}")
        
        if state.session_state == SessionState.IDLE:
            session_text = UIConstants.LABEL_READY
        else:
            session_type_text = (
                "工作中" if state.session_type == SessionType.WORK 
                else "休息中"
            )
            minutes_text = state.total_duration // 60
            session_text = f"{session_type_text} - {minutes_text}分钟"
            
            if state.is_paused:
                session_text += UIConstants.LABEL_PAUSED
        
        if self._components.session_label:
            self._components.session_label.config(text=session_text)
    
    def update_monitor_display(self, state: MonitorDisplayState) -> None:
        if self._components.visual_score_var:
            self._components.visual_score_var.set(f"{state.visual_focus:.2f}")
        
        if self._components.noise_level_var:
            self._components.noise_level_var.set(f"{state.noise_level:.2f}")
        
        if self._components.overall_focus_var:
            self._components.overall_focus_var.set(f"{state.overall_focus:.2f}")
        
        if self._components.distraction_count_var:
            self._components.distraction_count_var.set(str(state.distraction_count))
        
        if hasattr(self._components, 'overall_focus_label'):
            if state.overall_focus < FocusThresholds.FOCUS_LOW:
                self._components.overall_focus_label.config(foreground=ColorPalette.FOCUS_LOW)
            elif state.overall_focus < FocusThresholds.FOCUS_MEDIUM:
                self._components.overall_focus_label.config(foreground=ColorPalette.FOCUS_MEDIUM)
            else:
                self._components.overall_focus_label.config(foreground=ColorPalette.FOCUS_HIGH)
    
    def update_buttons_state(
        self, 
        session_active: bool,
        is_paused: bool
    ) -> None:
        if session_active:
            if self._components.start_btn:
                self._components.start_btn.config(state=tk.DISABLED)
            if self._components.break_btn:
                self._components.break_btn.config(state=tk.DISABLED)
            if self._components.pause_btn:
                self._components.pause_btn.config(state=tk.NORMAL)
                btn_text = UIConstants.BTN_RESUME if is_paused else UIConstants.BTN_PAUSE
                self._components.pause_btn.config(text=btn_text)
        else:
            if self._components.start_btn:
                self._components.start_btn.config(state=tk.NORMAL)
            if self._components.break_btn:
                self._components.break_btn.config(state=tk.NORMAL)
            if self._components.pause_btn:
                self._components.pause_btn.config(state=tk.DISABLED, text=UIConstants.BTN_PAUSE)
    
    def add_status_message(self, message: str) -> None:
        if self._components.status_text is None:
            return
        
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        self._components.status_text.config(state=tk.NORMAL)
        self._components.status_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self._components.status_text.see(tk.END)
        
        lines = self._components.status_text.get('1.0', tk.END).strip().split('\n')
        if len(lines) > 50:
            self._components.status_text.delete('1.0', '2.0')
        
        self._components.status_text.config(state=tk.DISABLED)
    
    def update_flow_label(self, text: str) -> None:
        if self._components.flow_label:
            self._components.flow_label.config(text=text)
    
    def get_work_duration_minutes(self) -> int:
        try:
            return int(self._components.work_duration_var.get() or "0")
        except (ValueError, TypeError):
            return DurationConstraints.DEFAULT_WORK_MINUTES
    
    def get_break_duration_minutes(self) -> int:
        try:
            return int(self._components.break_duration_var.get() or "0")
        except (ValueError, TypeError):
            return DurationConstraints.DEFAULT_BREAK_MINUTES
    
    def is_visual_monitoring_enabled(self) -> bool:
        return (
            self._components.enable_visual_var.get() 
            if self._components.enable_visual_var 
            else True
        )
    
    def is_audio_monitoring_enabled(self) -> bool:
        return (
            self._components.enable_audio_var.get() 
            if self._components.enable_audio_var 
            else True
        )
    
    def is_shield_enabled(self) -> bool:
        return (
            self._components.enable_shield_var.get() 
            if self._components.enable_shield_var 
            else True
        )
    
    @property
    def components(self) -> UIComponents:
        return self._components
    
    @property
    def root(self) -> tk.Tk:
        return self._root
