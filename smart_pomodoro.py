import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
from datetime import datetime
import os

from config import Config, init_data_dirs
from visual_monitor import VisualMonitor
from audio_monitor import AudioMonitor, PYAUDIO_AVAILABLE
from interference_shield import InterferenceShield
from flow_algorithm import FlowAlgorithm
from heatmap_visualizer import HeatmapVisualizer


class SmartPomodoroApp:
    def __init__(self, root):
        self.root = root
        self.root.title("基于行为感知的智能番茄工作法系统")
        self.root.geometry("900x700")
        self.root.resizable(True, True)
        
        init_data_dirs()
        
        self.visual_monitor = VisualMonitor()
        self.audio_monitor = AudioMonitor()
        self.interference_shield = InterferenceShield()
        self.flow_algorithm = FlowAlgorithm()
        self.heatmap_visualizer = HeatmapVisualizer()
        
        self.is_running = False
        self.is_break = False
        self.current_session_type = None
        self.remaining_seconds = 0
        self.total_duration = 0
        
        self.session_focus_samples = []
        self.session_distraction_count = 0
        self.last_visual_check = 0
        self.last_audio_check = 0
        
        self.overall_focus_score = 1.0
        
        self._create_ui()
        self._load_initial_settings()
        
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
    
    def _create_ui(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        timer_frame = ttk.LabelFrame(main_frame, text="计时器", padding="10")
        timer_frame.pack(fill=tk.X, pady=5)
        
        self.timer_label = ttk.Label(timer_frame, text="25:00", font=("Arial", 48, "bold"))
        self.timer_label.pack(pady=10)
        
        self.session_label = ttk.Label(timer_frame, text="准备开始", font=("Arial", 12))
        self.session_label.pack(pady=5)
        
        btn_frame = ttk.Frame(timer_frame)
        btn_frame.pack(pady=10)
        
        self.start_btn = ttk.Button(btn_frame, text="开始工作", command=self._start_work, width=15)
        self.start_btn.pack(side=tk.LEFT, padx=5)
        
        self.break_btn = ttk.Button(btn_frame, text="开始休息", command=self._start_break, width=15)
        self.break_btn.pack(side=tk.LEFT, padx=5)
        
        self.pause_btn = ttk.Button(btn_frame, text="暂停", command=self._toggle_pause, width=15, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=5)
        
        self.reset_btn = ttk.Button(btn_frame, text="重置", command=self._reset_timer, width=15)
        self.reset_btn.pack(side=tk.LEFT, padx=5)
        
        monitor_frame = ttk.LabelFrame(main_frame, text="实时监测", padding="10")
        monitor_frame.pack(fill=tk.X, pady=5)
        
        status_grid = ttk.Frame(monitor_frame)
        status_grid.pack(fill=tk.X)
        
        ttk.Label(status_grid, text="视觉专注度:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        self.visual_score_var = tk.StringVar(value="1.00")
        self.visual_score_label = ttk.Label(status_grid, textvariable=self.visual_score_var, font=("Arial", 10, "bold"))
        self.visual_score_label.grid(row=0, column=1, sticky=tk.W, padx=5)
        
        ttk.Label(status_grid, text="噪音级别:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=3)
        self.noise_level_var = tk.StringVar(value="0.00")
        self.noise_level_label = ttk.Label(status_grid, textvariable=self.noise_level_var, font=("Arial", 10, "bold"))
        self.noise_level_label.grid(row=0, column=3, sticky=tk.W, padx=5)
        
        ttk.Label(status_grid, text="综合专注度:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=3)
        self.overall_focus_var = tk.StringVar(value="1.00")
        self.overall_focus_label = ttk.Label(status_grid, textvariable=self.overall_focus_var, font=("Arial", 12, "bold"))
        self.overall_focus_label.grid(row=1, column=1, sticky=tk.W, padx=5)
        
        ttk.Label(status_grid, text="分心次数:").grid(row=1, column=2, sticky=tk.W, padx=5, pady=3)
        self.distraction_count_var = tk.StringVar(value="0")
        self.distraction_count_label = ttk.Label(status_grid, textvariable=self.distraction_count_var, font=("Arial", 10, "bold"))
        self.distraction_count_label.grid(row=1, column=3, sticky=tk.W, padx=5)
        
        self.status_text = tk.Text(monitor_frame, height=3, state=tk.DISABLED, font=("Arial", 9))
        self.status_text.pack(fill=tk.X, pady=5)
        
        settings_frame = ttk.LabelFrame(main_frame, text="设置与状态", padding="10")
        settings_frame.pack(fill=tk.X, pady=5)
        
        settings_grid = ttk.Frame(settings_frame)
        settings_grid.pack(fill=tk.X)
        
        ttk.Label(settings_grid, text="工作时长:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        self.work_duration_var = tk.StringVar(value="25")
        work_spin = ttk.Spinbox(settings_grid, from_=15, to=45, textvariable=self.work_duration_var, width=10)
        work_spin.grid(row=0, column=1, sticky=tk.W, padx=5)
        ttk.Label(settings_grid, text="分钟").grid(row=0, column=2, sticky=tk.W, padx=2)
        
        ttk.Label(settings_grid, text="休息时长:").grid(row=0, column=3, sticky=tk.W, padx=15, pady=3)
        self.break_duration_var = tk.StringVar(value="5")
        break_spin = ttk.Spinbox(settings_grid, from_=3, to=10, textvariable=self.break_duration_var, width=10)
        break_spin.grid(row=0, column=4, sticky=tk.W, padx=5)
        ttk.Label(settings_grid, text="分钟").grid(row=0, column=5, sticky=tk.W, padx=2)
        
        self.enable_visual_var = tk.BooleanVar(value=True)
        self.enable_visual_check = ttk.Checkbutton(settings_grid, text="启用视觉监测", variable=self.enable_visual_var)
        self.enable_visual_check.grid(row=1, column=0, columnspan=2, sticky=tk.W, padx=5, pady=5)
        
        self.enable_audio_var = tk.BooleanVar(value=True)
        self.enable_audio_check = ttk.Checkbutton(settings_grid, text="启用音频监测", variable=self.enable_audio_var)
        self.enable_audio_check.grid(row=1, column=2, columnspan=2, sticky=tk.W, padx=5, pady=5)
        
        self.enable_shield_var = tk.BooleanVar(value=True)
        self.enable_shield_check = ttk.Checkbutton(settings_grid, text="启用干扰屏蔽", variable=self.enable_shield_var)
        self.enable_shield_check.grid(row=1, column=4, columnspan=2, sticky=tk.W, padx=5, pady=5)
        
        action_frame = ttk.Frame(settings_grid)
        action_frame.grid(row=2, column=0, columnspan=6, sticky=tk.W, pady=5)
        
        self.calibrate_btn = ttk.Button(action_frame, text="校准麦克风", command=self._calibrate_audio, width=15)
        self.calibrate_btn.pack(side=tk.LEFT, padx=5)
        
        self.stats_btn = ttk.Button(action_frame, text="查看统计", command=self._show_statistics, width=15)
        self.stats_btn.pack(side=tk.LEFT, padx=5)
        
        self.report_btn = ttk.Button(action_frame, text="生成报告", command=self._generate_reports, width=15)
        self.report_btn.pack(side=tk.LEFT, padx=5)
        
        self.flow_label = ttk.Label(settings_frame, text="", font=("Arial", 9), foreground="blue")
        self.flow_label.pack(anchor=tk.W, pady=5)
    
    def _load_initial_settings(self):
        work_min, break_min = self.flow_algorithm.get_current_durations()
        self.work_duration_var.set(str(int(work_min / 60)))
        self.break_duration_var.set(str(int(break_min / 60)))
        
        stats = self.flow_algorithm.get_statistics()
        self.flow_label.config(
            text=f"心流得分: {stats['flow_score']:.2f} | "
                 f"平均专注度: {stats['average_focus']:.2f} | "
                 f"今日: {stats['today_sessions']} 会话, {stats['today_work_minutes']:.0f} 分钟"
        )
    
    def _update_timer_display(self):
        minutes = self.remaining_seconds // 60
        seconds = self.remaining_seconds % 60
        self.timer_label.config(text=f"{minutes:02d}:{seconds:02d}")
    
    def _start_work(self):
        work_minutes = int(self.work_duration_var.get())
        self.total_duration = work_minutes * 60
        self.remaining_seconds = self.total_duration
        self.is_break = False
        self.current_session_type = 'work'
        
        self.session_focus_samples = []
        self.session_distraction_count = 0
        
        self.session_label.config(text=f"工作中 - {work_minutes}分钟")
        self._start_monitoring()
        self._start_timer()
    
    def _start_break(self):
        break_minutes = int(self.break_duration_var.get())
        self.total_duration = break_minutes * 60
        self.remaining_seconds = self.total_duration
        self.is_break = True
        self.current_session_type = 'break'
        
        self.session_label.config(text=f"休息中 - {break_minutes}分钟")
        self._stop_monitoring()
        self._start_timer()
    
    def _start_timer(self):
        self.is_running = True
        self.start_btn.config(state=tk.DISABLED)
        self.break_btn.config(state=tk.DISABLED)
        self.pause_btn.config(state=tk.NORMAL)
        self._update_timer_display()
        self._timer_loop()
    
    def _timer_loop(self):
        if not self.is_running:
            return
        
        if self.remaining_seconds > 0:
            self.remaining_seconds -= 1
            self._update_timer_display()
            self.root.after(1000, self._timer_loop)
        else:
            self._on_session_complete()
    
    def _toggle_pause(self):
        if self.is_running:
            self.is_running = False
            self.pause_btn.config(text="继续")
            self.session_label.config(text=self.session_label.cget("text") + " (已暂停)")
        else:
            self.is_running = True
            self.pause_btn.config(text="暂停")
            current_text = self.session_label.cget("text")
            if " (已暂停)" in current_text:
                self.session_label.config(text=current_text.replace(" (已暂停)", ""))
            self._timer_loop()
    
    def _reset_timer(self):
        self.is_running = False
        self._stop_monitoring()
        
        work_min, break_min = self.flow_algorithm.get_current_durations()
        self.remaining_seconds = work_min
        self.total_duration = work_min
        
        self._update_timer_display()
        self.session_label.config(text="准备开始")
        
        self.start_btn.config(state=tk.NORMAL)
        self.break_btn.config(state=tk.NORMAL)
        self.pause_btn.config(state=tk.DISABLED, text="暂停")
    
    def _on_session_complete(self):
        self.is_running = False
        
        if self.current_session_type == 'work':
            avg_focus = 0.5
            if self.session_focus_samples:
                avg_focus = sum(s['focus_score'] for s in self.session_focus_samples) / len(self.session_focus_samples)
            
            self.flow_algorithm.record_session(
                'work',
                self.total_duration,
                avg_focus,
                self.session_distraction_count
            )
            
            work_min, break_min = self.flow_algorithm.adjust_durations()
            self.work_duration_var.set(str(int(work_min / 60)))
            self.break_duration_var.set(str(int(break_min / 60)))
            
            for sample in self.session_focus_samples:
                self.flow_algorithm.add_focus_sample(sample['focus_score'], sample['timestamp'])
            
            messagebox.showinfo("工作完成!", 
                f"工作会话完成!\n"
                f"平均专注度: {avg_focus:.2f}\n"
                f"分心次数: {self.session_distraction_count}\n\n"
                f"建议下次工作: {int(work_min/60)}分钟\n"
                f"建议休息: {int(break_min/60)}分钟")
        
        else:
            self.flow_algorithm.record_session('break', self.total_duration, 0.5, 0)
            messagebox.showinfo("休息结束!", "休息时间结束，准备好开始工作了吗？")
        
        self._stop_monitoring()
        self.reset()
        self._load_initial_settings()
    
    def _start_monitoring(self):
        if self.enable_visual_var.get():
            if not self.visual_monitor.start():
                self._log_status("警告: 无法启动摄像头监测")
        
        if self.enable_audio_var.get() and PYAUDIO_AVAILABLE:
            if not self.audio_monitor.start_monitoring():
                self._log_status("警告: 无法启动音频监测")
        
        self._monitoring_loop()
    
    def _stop_monitoring(self):
        self.visual_monitor.stop()
        self.audio_monitor.stop_monitoring()
        self.interference_shield.deactivate()
    
    def _monitoring_loop(self):
        if not self.is_running or self.is_break:
            return
        
        current_time = time.time()
        
        visual_focus = 1.0
        visual_reasons = []
        
        if self.enable_visual_var.get():
            if current_time - self.last_visual_check >= Config.VISUAL_CHECK_INTERVAL:
                frame = self.visual_monitor.capture_frame()
                if frame is not None:
                    visual_focus = self.visual_monitor.analyze_focus(frame)
                    status = self.visual_monitor.get_status()
                    visual_reasons = status['distraction_reasons']
                    self.visual_score_var.set(f"{visual_focus:.2f}")
                self.last_visual_check = current_time
        
        noise_focus_impact = 0.0
        audio_reasons = []
        
        if self.enable_audio_var.get() and PYAUDIO_AVAILABLE:
            audio_status = self.audio_monitor.get_status()
            self.noise_level_var.set(f"{audio_status['noise_level']:.2f}")
            
            noise_focus_impact, audio_reasons = self.audio_monitor.get_focus_impact()
        
        overall_focus = visual_focus * (1 - noise_focus_impact * 0.3)
        overall_focus = max(0.0, min(1.0, overall_focus))
        self.overall_focus_score = overall_focus
        self.overall_focus_var.set(f"{overall_focus:.2f}")
        
        timestamp = datetime.now().isoformat()
        self.session_focus_samples.append({
            'timestamp': timestamp,
            'focus_score': overall_focus
        })
        self.flow_algorithm.add_focus_sample(overall_focus, timestamp)
        
        all_reasons = visual_reasons + audio_reasons
        if all_reasons:
            self.session_distraction_count += 1
            self.distraction_count_var.set(str(self.session_distraction_count))
            reason_text = ", ".join(all_reasons)
            self._log_status(f"分心检测: {reason_text}")
        
        if self.enable_shield_var.get() and self.current_session_type == 'work':
            self.interference_shield.update_based_on_focus(
                overall_focus, visual_reasons, audio_reasons
            )
        
        if overall_focus < 0.5:
            self.overall_focus_label.config(foreground='red')
        elif overall_focus < 0.7:
            self.overall_focus_label.config(foreground='orange')
        else:
            self.overall_focus_label.config(foreground='green')
        
        self.root.after(500, self._monitoring_loop)
    
    def _log_status(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.status_text.config(state=tk.NORMAL)
        self.status_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.status_text.see(tk.END)
        self.status_text.config(state=tk.DISABLED)
        
        lines = self.status_text.get('1.0', tk.END).strip().split('\n')
        if len(lines) > 50:
            self.status_text.config(state=tk.NORMAL)
            self.status_text.delete('1.0', '2.0')
            self.status_text.config(state=tk.DISABLED)
    
    def _calibrate_audio(self):
        if not PYAUDIO_AVAILABLE:
            messagebox.showwarning("警告", "未安装pyaudio，无法进行音频校准")
            return
        
        if messagebox.askyesno("麦克风校准", "即将进行麦克风校准，请保持安静。\n\n是否开始校准？"):
            self._log_status("开始麦克风校准...")
            
            def calibrate_thread():
                if self.audio_monitor.calibrate(3.0):
                    self.root.after(0, lambda: self._log_status("麦克风校准完成"))
                    self.root.after(0, lambda: messagebox.showinfo("完成", "麦克风校准完成！"))
                else:
                    self.root.after(0, lambda: self._log_status("麦克风校准失败"))
                    self.root.after(0, lambda: messagebox.showerror("错误", "麦克风校准失败"))
            
            threading.Thread(target=calibrate_thread, daemon=True).start()
    
    def _show_statistics(self):
        stats = self.flow_algorithm.get_statistics()
        recommendations = self.flow_algorithm.get_recommendations()
        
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
    
    def _generate_reports(self):
        self._log_status("正在生成报告...")
        
        def generate_thread():
            all_samples = self.flow_algorithm.focus_history + self.session_focus_samples
            all_sessions = self.flow_algorithm.session_history
            
            reports = self.heatmap_visualizer.generate_all_reports(all_samples, all_sessions)
            
            if reports:
                report_text = "报告已生成:\n\n"
                for name, path in reports.items():
                    report_text += f"- {name}: {path}\n"
                report_text += f"\n报告目录: {Config.HEATMAP_DIR}"
                
                self.root.after(0, lambda: self._log_status("报告生成完成"))
                self.root.after(0, lambda: messagebox.showinfo("报告完成", report_text))
            else:
                self.root.after(0, lambda: self._log_status("没有足够的数据生成报告"))
                self.root.after(0, lambda: messagebox.showwarning("提示", "没有足够的数据生成报告。请先完成一些工作会话。"))
        
        threading.Thread(target=generate_thread, daemon=True).start()
    
    def _on_closing(self):
        self._stop_monitoring()
        self.is_running = False
        self.root.destroy()
    
    def reset(self):
        self._reset_timer()


def main():
    root = tk.Tk()
    app = SmartPomodoroApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
