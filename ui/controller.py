import tkinter as tk
from tkinter import messagebox
import threading
import logging
from typing import Optional, Dict, Any

from core import (
    get_event_bus, Event, EventType,
    handle_errors, ServiceContainer, IService,
    SessionType, SessionState
)
from services import (
    create_monitor_coordinator, create_shield_service, create_flow_service,
    MonitorCoordinator, ShieldService, FlowService, PYAUDIO_AVAILABLE
)
from ui import MainViewModel, MainView, TimerState, MonitorDisplayState
from .heatmap_visualizer import HeatmapVisualizer

logger = logging.getLogger(__name__)


class AppController:
    def __init__(self, root: tk.Tk):
        self._root = root
        self._is_initialized = False
        
        self._container = ServiceContainer()
        
        self._monitor_coordinator: Optional[MonitorCoordinator] = None
        self._shield_service: Optional[ShieldService] = None
        self._flow_service: Optional[FlowService] = None
        self._heatmap_visualizer: Optional[HeatmapVisualizer] = None
        
        self._view_model: Optional[MainViewModel] = None
        self._view: Optional[MainView] = None
        
        self._event_bus = get_event_bus()
        self._setup_event_handlers()
        
        self._ui_update_id: Optional[str] = None
    
    def _setup_event_handlers(self) -> None:
        self._event_bus.subscribe(
            EventType.ERROR_OCCURRED, 
            self._on_error_occurred
        )
        self._event_bus.subscribe(
            EventType.WARNING_RAISED,
            self._on_warning_raised
        )
        self._event_bus.subscribe(
            EventType.SESSION_COMPLETED,
            self._on_session_completed_event
        )
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=True,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        self._initialize_services()
        self._initialize_ui()
        self._connect_callbacks()
        self._load_initial_settings()
        
        self._is_initialized = True
        logger.info("Application controller initialized")
        return True
    
    def _initialize_services(self) -> None:
        self._monitor_coordinator = create_monitor_coordinator()
        self._container.register_singleton(MonitorCoordinator, self._monitor_coordinator)
        
        self._shield_service = create_shield_service(self._root)
        self._container.register_singleton(ShieldService, self._shield_service)
        
        self._flow_service = create_flow_service()
        self._container.register_singleton(FlowService, self._flow_service)
        
        self._heatmap_visualizer = HeatmapVisualizer()
    
    def _initialize_ui(self) -> None:
        self._view = MainView(self._root)
        
        self._view_model = MainViewModel(
            monitor_coordinator=self._monitor_coordinator,
            shield_service=self._shield_service,
            flow_service=self._flow_service
        )
    
    def _connect_callbacks(self) -> None:
        if self._view_model:
            self._view_model.bind_callback('timer_updated', self._on_timer_updated)
            self._view_model.bind_callback('monitor_updated', self._on_monitor_updated)
            self._view_model.bind_callback('session_changed', self._on_session_changed)
            self._view_model.bind_callback('status_message', self._on_status_message)
            self._view_model.bind_callback('stats_updated', self._on_stats_updated)
        
        if self._view:
            self._view.bind_callback('start_work', self._on_view_start_work)
            self._view.bind_callback('start_break', self._on_view_start_break)
            self._view.bind_callback('toggle_pause', self._on_view_toggle_pause)
            self._view.bind_callback('reset', self._on_view_reset)
            self._view.bind_callback('calibrate_audio', self._on_view_calibrate_audio)
            self._view.bind_callback('show_stats', self._on_view_show_stats)
            self._view.bind_callback('generate_report', self._on_view_generate_report)
            self._view.bind_callback('setting_changed', self._on_view_setting_changed)
    
    def _load_initial_settings(self) -> None:
        if self._flow_service and self._view:
            work_secs = self._flow_service.current_work_duration
            break_secs = self._flow_service.current_break_duration
            
            if self._view.components.work_duration_var:
                self._view.components.work_duration_var.set(str(work_secs // 60))
            
            if self._view.components.break_duration_var:
                self._view.components.break_duration_var.set(str(break_secs // 60))
            
            stats = self._flow_service.get_statistics()
            flow_text = (
                f"心流得分: {stats['flow_score']:.2f} | "
                f"平均专注度: {stats['average_focus']:.2f} | "
                f"今日: {stats['today_sessions']} 会话, {stats['today_work_minutes']:.0f} 分钟"
            )
            self._view.update_flow_label(flow_text)
        
        if self._view and self._view_model:
            initial_state = TimerState(
                remaining_seconds=self._view_model.get_work_duration(),
                total_duration=self._view_model.get_work_duration()
            )
            self._view.update_timer_display(initial_state)
    
    def _on_timer_updated(self, state: TimerState) -> None:
        if self._view:
            self._view.update_timer_display(state)
            self._view.update_buttons_state(
                session_active=self._view_model.is_session_active() if self._view_model else False,
                is_paused=self._view_model.is_paused() if self._view_model else False
            )
    
    def _on_monitor_updated(self, state: MonitorDisplayState) -> None:
        if self._view:
            self._view.update_monitor_display(state)
    
    def _on_session_changed(self, state: TimerState) -> None:
        if self._view:
            self._view.update_timer_display(state)
            self._view.update_buttons_state(
                session_active=state.session_state in (SessionState.RUNNING, SessionState.PAUSED),
                is_paused=state.is_paused
            )
    
    def _on_status_message(self, message: str) -> None:
        if self._view:
            self._view.add_status_message(message)
    
    def _on_stats_updated(self, data: Dict[str, Any]) -> None:
        if self._view and self._flow_service:
            stats = self._flow_service.get_statistics()
            flow_text = (
                f"心流得分: {stats['flow_score']:.2f} | "
                f"平均专注度: {stats['average_focus']:.2f} | "
                f"今日: {stats['today_sessions']} 会话, {stats['today_work_minutes']:.0f} 分钟"
            )
            self._view.update_flow_label(flow_text)
    
    def _on_view_start_work(self) -> None:
        if self._view_model:
            if self._view and self._monitor_coordinator:
                self._monitor_coordinator.enable_visual = self._view.is_visual_monitoring_enabled()
                self._monitor_coordinator.enable_audio = self._view.is_audio_monitoring_enabled()
            
            success = self._view_model.start_work_session()
            if success:
                if self._view:
                    self._view.add_status_message("工作会话已开始")
    
    def _on_view_start_break(self) -> None:
        if self._view_model:
            success = self._view_model.start_break_session()
            if success:
                if self._view:
                    self._view.add_status_message("休息会话已开始")
    
    def _on_view_toggle_pause(self) -> None:
        if self._view_model:
            self._view_model.toggle_pause()
            if self._view:
                is_paused = self._view_model.is_paused()
                status = "已暂停" if is_paused else "已恢复"
                self._view.add_status_message(f"会话{status}")
    
    def _on_view_reset(self) -> None:
        if self._view_model:
            self._view_model.reset()
            if self._view:
                self._view.add_status_message("计时器已重置")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def _on_view_calibrate_audio(self) -> None:
        if not PYAUDIO_AVAILABLE:
            messagebox.showwarning("警告", "未安装pyaudio，无法进行音频校准")
            return
        
        if messagebox.askyesno(
            "麦克风校准",
            "即将进行麦克风校准，请保持安静。\n\n是否开始校准？"
        ):
            if self._view:
                self._view.add_status_message("开始麦克风校准...")
            
            def calibrate_thread():
                success = False
                if self._view_model:
                    success = self._view_model.calibrate_audio(duration_seconds=3.0)
                
                if success:
                    self._root.after(
                        0, 
                        lambda: self._on_calibration_complete(True)
                    )
                else:
                    self._root.after(
                        0,
                        lambda: self._on_calibration_complete(False)
                    )
            
            thread = threading.Thread(target=calibrate_thread, daemon=True)
            thread.start()
    
    def _on_calibration_complete(self, success: bool) -> None:
        if self._view:
            if success:
                self._view.add_status_message("麦克风校准完成")
                messagebox.showinfo("完成", "麦克风校准完成！")
            else:
                self._view.add_status_message("麦克风校准失败")
                messagebox.showerror("错误", "麦克风校准失败")
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def _on_view_show_stats(self) -> None:
        if self._flow_service is None:
            messagebox.showwarning("警告", "统计服务不可用")
            return
        
        stats = self._flow_service.get_statistics()
        recommendations = self._flow_service.get_recommendations()
        
        stats_text = (
            f"=== 统计数据 ===\n\n"
            f"总工作时长: {stats['total_work_minutes']:.0f} 分钟\n"
            f"总会话数: {stats['total_sessions']} 次\n\n"
            f"今日工作: {stats['today_work_minutes']:.0f} 分钟\n"
            f"今日会话: {stats['today_sessions']} 次\n\n"
            f"平均专注度: {stats['average_focus']:.2f}\n"
            f"一致性得分: {stats['consistency_score']:.2f}\n"
            f"心流得分: {stats['flow_score']:.2f}\n\n"
            f"当前设置:\n"
            f"  工作时长: {stats['current_work_duration']/60:.0f} 分钟\n"
            f"  休息时长: {stats['current_break_duration']/60:.0f} 分钟\n"
        )
        
        if recommendations:
            stats_text += "\n=== 建议 ===\n"
            for rec in recommendations:
                stats_text += f"- {rec}\n"
        
        messagebox.showinfo("统计数据", stats_text)
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def _on_view_generate_report(self) -> None:
        if self._heatmap_visualizer is None:
            messagebox.showwarning("警告", "报告生成服务不可用")
            return
        
        if self._view:
            self._view.add_status_message("正在生成报告...")
        
        def generate_thread():
            try:
                all_samples = []
                all_sessions = []
                
                if self._flow_service:
                    if hasattr(self._flow_service, '_focus_history'):
                        for entry in self._flow_service._focus_history:
                            sample = {
                                'timestamp': entry.timestamp,
                                'focus_score': entry.focus_score
                            }
                            all_samples.append(sample)
                    
                    if hasattr(self._flow_service, '_session_history'):
                        for entry in self._flow_service._session_history:
                            session = {
                                'timestamp': entry.timestamp,
                                'type': entry.session_type,
                                'duration': entry.duration,
                                'avg_focus': entry.avg_focus,
                                'distraction_count': entry.distraction_count
                            }
                            all_sessions.append(session)
                
                if self._view_model:
                    recording = self._view_model.get_recording_state()
                    for sample in recording.samples:
                        converted = {
                            'timestamp': sample['timestamp'],
                            'focus_score': sample['overall_focus']
                        }
                        all_samples.append(converted)
                
                reports = self._heatmap_visualizer.generate_all_reports(
                    all_samples, all_sessions
                )
                
                if reports:
                    report_text = "报告已生成:\n\n"
                    for name, path in reports.items():
                        report_text += f"- {name}: {path}\n"
                    report_text += f"\n报告目录: {self._heatmap_visualizer._heatmap_dir}"
                    
                    self._root.after(
                        0,
                        lambda: self._on_report_generated(True, report_text)
                    )
                else:
                    self._root.after(
                        0,
                        lambda: self._on_report_generated(False, "没有足够的数据生成报告。请先完成一些工作会话。")
                    )
                    
            except Exception as e:
                logger.error(f"Error generating report: {e}")
                self._root.after(
                    0,
                    lambda: self._on_report_generated(False, f"生成报告时出错: {e}")
                )
        
        thread = threading.Thread(target=generate_thread, daemon=True)
        thread.start()
    
    def _on_report_generated(self, success: bool, message: str) -> None:
        if self._view:
            if success:
                self._view.add_status_message("报告生成完成")
                messagebox.showinfo("报告完成", message)
            else:
                self._view.add_status_message("报告生成失败")
                messagebox.showwarning("提示", message)
    
    def _on_view_setting_changed(self, setting_type: str) -> None:
        if not self._view or not self._monitor_coordinator:
            return
        
        if setting_type == 'visual_monitor':
            self._monitor_coordinator.enable_visual = self._view.is_visual_monitoring_enabled()
        
        elif setting_type == 'audio_monitor':
            self._monitor_coordinator.enable_audio = self._view.is_audio_monitoring_enabled()
        
        elif setting_type in ('work_duration', 'break_duration'):
            pass
    
    def _on_error_occurred(self, event: Event) -> None:
        message = event.get('message', '未知错误')
        error_code = event.get('error_code', 'UNKNOWN')
        logger.error(f"Application error [{error_code}]: {message}")
        
        recoverable = event.get('recoverable', True)
        if not recoverable:
            messagebox.showerror(
                "错误",
                f"发生不可恢复的错误:\n{message}\n\n错误代码: {error_code}"
            )
    
    def _on_warning_raised(self, event: Event) -> None:
        message = event.get('message', '警告')
        if self._view:
            self._view.add_status_message(f"警告: {message}")
        logger.warning(message)
    
    def _on_session_completed_event(self, event: Event) -> None:
        session_type = event.get('session_type', 'work')
        
        if session_type == 'work':
            if self._flow_service:
                self._flow_service.adjust_durations()
            
            if self._flow_service and self._view:
                stats = self._flow_service.get_statistics()
                msg = (
                    f"工作会话完成!\n"
                    f"平均专注度: {stats.get('average_focus', 0.5):.2f}\n\n"
                    f"建议下次工作: {stats.get('current_work_duration', 25*60)//60}分钟\n"
                    f"建议休息: {stats.get('current_break_duration', 5*60)//60}分钟"
                )
                messagebox.showinfo("工作完成!", msg)
                
                self._load_initial_settings()
        
        else:
            messagebox.showinfo(
                "休息结束!", 
                "休息时间结束，准备好开始工作了吗？"
            )
    
    def shutdown(self) -> None:
        logger.info("Application shutdown initiated")
        
        if self._view_model:
            self._view_model.shutdown()
        
        if self._shield_service:
            self._shield_service.shutdown()
        
        if self._monitor_coordinator:
            self._monitor_coordinator.shutdown()
        
        if self._flow_service:
            self._flow_service.shutdown()
        
        self._container.shutdown_all()
        logger.info("Application shutdown complete")


def create_app_controller(root: tk.Tk) -> AppController:
    controller = AppController(root)
    controller.initialize()
    return controller
