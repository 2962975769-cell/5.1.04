import tkinter as tk
import threading
import time
from config import Config


class InterferenceShield:
    def __init__(self):
        self.is_active = False
        self.shield_level = 0
        
        self.blur_window = None
        self.blur_intensity = Config.BLUR_INTENSITY
        
        self.notification_window = None
        self.last_notification_time = 0
        self.notification_cooldown = 3.0
        
        self.on_shield_activated = None
        self.on_shield_deactivated = None
        
        self.lock = threading.Lock()
    
    def activate(self, level=1, reasons=None):
        with self.lock:
            if not self.is_active or self.shield_level < level:
                self.is_active = True
                self.shield_level = level
                
                self._apply_shield(level, reasons)
                
                if self.on_shield_activated:
                    self.on_shield_activated(level, reasons)
    
    def deactivate(self):
        with self.lock:
            if self.is_active:
                self.is_active = False
                self.shield_level = 0
                
                self._remove_shield()
                
                if self.on_shield_deactivated:
                    self.on_shield_deactivated()
    
    def _apply_shield(self, level, reasons):
        if level >= 1:
            self._show_overlay(level)
        
        if level >= 2:
            self._show_notification(reasons)
    
    def _remove_shield(self):
        self._hide_overlay()
        self._hide_notification()
    
    def _show_overlay(self, level):
        if self.blur_window is None:
            self.blur_window = tk.Toplevel()
            self.blur_window.attributes('-topmost', True)
            self.blur_window.overrideredirect(True)
            self.blur_window.attributes('-alpha', 0.7)
            
            screen_width = self.blur_window.winfo_screenwidth()
            screen_height = self.blur_window.winfo_screenheight()
            self.blur_window.geometry(f"{screen_width}x{screen_height}+0+0")
            
            canvas = tk.Canvas(self.blur_window, width=screen_width, height=screen_height,
                              bg='black', highlightthickness=0)
            canvas.pack(fill=tk.BOTH, expand=True)
            
            alpha_value = int(180 if level >= 2 else 120)
            canvas.configure(bg=f'#{alpha_value:02x}{alpha_value:02x}{alpha_value:02x}')
            
            center_x = screen_width // 2
            center_y = screen_height // 2
            
            canvas.create_text(center_x, center_y - 50,
                              text="⚠️ 检测到分心",
                              font=("Arial", 36, "bold"),
                              fill="red")
            
            canvas.create_text(center_x, center_y + 10,
                              text="请回到工作状态",
                              font=("Arial", 24),
                              fill="white")
            
            canvas.create_text(center_x, center_y + 80,
                              text="点击任意位置或按ESC继续",
                              font=("Arial", 16),
                              fill="gray")
            
            self.blur_window.bind('<Button-1>', lambda e: self._on_overlay_click())
            self.blur_window.bind('<Key>', lambda e: self._on_key_press(e))
            self.blur_window.focus_set()
            
            self.blur_window.update()
    
    def _hide_overlay(self):
        if self.blur_window is not None:
            try:
                self.blur_window.destroy()
            except:
                pass
            self.blur_window = None
    
    def _show_notification(self, reasons):
        current_time = time.time()
        if current_time - self.last_notification_time < self.notification_cooldown:
            return
        
        self.last_notification_time = current_time
        
        try:
            self._hide_notification()
            
            self.notification_window = tk.Toplevel()
            self.notification_window.attributes('-topmost', True)
            self.notification_window.overrideredirect(True)
            self.notification_window.attributes('-alpha', 0.9)
            
            screen_width = self.notification_window.winfo_screenwidth()
            window_width = 400
            window_height = 150
            x_position = screen_width - window_width - 20
            y_position = 20
            
            self.notification_window.geometry(
                f"{window_width}x{window_height}+{x_position}+{y_position}"
            )
            
            self.notification_window.configure(bg='#2c3e50')
            
            title = tk.Label(self.notification_window,
                            text="⚠️ 专注力提醒",
                            font=("Arial", 16, "bold"),
                            bg='#2c3e50',
                            fg='white')
            title.pack(pady=10)
            
            reason_text = ", ".join(reasons) if reasons else "检测到分心"
            message = tk.Label(self.notification_window,
                               text=reason_text,
                               font=("Arial", 12),
                               bg='#2c3e50',
                               fg='#ecf0f1',
                               wraplength=350)
            message.pack(pady=5)
            
            dismiss_btn = tk.Button(self.notification_window,
                                    text="我知道了",
                                    command=self._hide_notification,
                                    bg='#3498db',
                                    fg='white',
                                    relief=tk.FLAT,
                                    cursor='hand2')
            dismiss_btn.pack(pady=10)
            
            self.notification_window.after(5000, self._hide_notification)
            
            self.notification_window.update()
            
        except Exception as e:
            print(f"Error showing notification: {e}")
    
    def _hide_notification(self):
        if self.notification_window is not None:
            try:
                self.notification_window.destroy()
            except:
                pass
            self.notification_window = None
    
    def _on_overlay_click(self):
        self.deactivate()
    
    def _on_key_press(self, event):
        if event.keysym == 'Escape':
            self.deactivate()
    
    def update_based_on_focus(self, focus_score, visual_reasons, audio_reasons):
        all_reasons = visual_reasons + audio_reasons
        
        if focus_score < 0.4:
            self.activate(level=2, reasons=all_reasons)
        elif focus_score < 0.6:
            self.activate(level=1, reasons=all_reasons)
        elif self.is_active:
            self.deactivate()
    
    def get_status(self):
        return {
            "is_active": self.is_active,
            "shield_level": self.shield_level,
            "has_overlay": self.blur_window is not None,
            "has_notification": self.notification_window is not None
        }


if __name__ == "__main__":
    import tkinter as tk
    
    root = tk.Tk()
    root.withdraw()
    
    print("Testing Interference Shield...")
    print("Test 1: Activating level 1 shield")
    
    shield = InterferenceShield()
    shield.activate(level=1, reasons=["Looking away from screen"])
    
    time.sleep(2)
    
    print("Test 2: Activating level 2 shield")
    shield.activate(level=2, reasons=["No face detected", "High noise"])
    
    time.sleep(3)
    
    print("Test 3: Deactivating shield")
    shield.deactivate()
    
    time.sleep(1)
    
    print("Test completed.")
    
    root.quit()
