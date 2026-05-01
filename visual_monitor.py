import cv2
import numpy as np
import time
from config import Config


class VisualMonitor:
    def __init__(self, camera_index=None):
        self.camera_index = camera_index or Config.CAMERA_INDEX
        self.cap = None
        self.face_cascade = None
        self.is_running = False
        
        self.face_detected = False
        self.face_position = None
        self.face_size = 0
        self.gaze_direction = "center"
        self.head_movement = 0.0
        self.last_face_position = None
        
        self.focus_score = 1.0
        self.distraction_reasons = []
        
        self._init_cascade()
    
    def _init_cascade(self):
        try:
            cascade_paths = [
                cv2.data.haarcascades + "haarcascade_frontalface_default.xml",
                "haarcascade_frontalface_default.xml"
            ]
            for path in cascade_paths:
                try:
                    self.face_cascade = cv2.CascadeClassifier(path)
                    if not self.face_cascade.empty():
                        break
                except:
                    continue
        except Exception as e:
            print(f"Warning: Could not load face cascade: {e}")
            self.face_cascade = None
    
    def start(self):
        try:
            self.cap = cv2.VideoCapture(self.camera_index)
            if not self.cap.isOpened():
                print("Warning: Could not open camera")
                return False
            self.is_running = True
            return True
        except Exception as e:
            print(f"Error starting camera: {e}")
            return False
    
    def stop(self):
        self.is_running = False
        if self.cap is not None:
            self.cap.release()
            self.cap = None
    
    def capture_frame(self):
        if not self.is_running or self.cap is None:
            return None
        ret, frame = self.cap.read()
        if not ret:
            return None
        return frame
    
    def detect_face(self, frame):
        if self.face_cascade is None:
            return None
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(60, 60)
        )
        
        if len(faces) == 0:
            self.face_detected = False
            return None
        
        main_face = max(faces, key=lambda rect: rect[2] * rect[3])
        x, y, w, h = main_face
        
        self.face_detected = True
        self.face_size = w * h
        
        if self.last_face_position is not None:
            old_x, old_y = self.last_face_position
            movement = np.sqrt((x - old_x) ** 2 + (y - old_y) ** 2)
            self.head_movement = movement / (frame.shape[1] * 0.1)
        else:
            self.head_movement = 0.0
        
        self.last_face_position = (x, y)
        
        center_x = x + w / 2
        frame_center_x = frame.shape[1] / 2
        deviation = (center_x - frame_center_x) / frame_center_x
        
        if deviation < -0.3:
            self.gaze_direction = "left"
        elif deviation > 0.3:
            self.gaze_direction = "right"
        else:
            self.gaze_direction = "center"
        
        return main_face
    
    def analyze_focus(self, frame):
        self.distraction_reasons = []
        
        if frame is None:
            self.face_detected = False
            self.focus_score = 0.0
            self.distraction_reasons.append("No camera feed")
            return self.focus_score
        
        face = self.detect_face(frame)
        
        if not self.face_detected:
            self.focus_score = 0.0
            self.distraction_reasons.append("No face detected")
            return self.focus_score
        
        score = 1.0
        
        if self.gaze_direction != "center":
            score -= 0.3
            self.distraction_reasons.append(f"Looking {self.gaze_direction}")
        
        if self.head_movement > 0.5:
            score -= min(0.3, self.head_movement * 0.2)
            self.distraction_reasons.append("Head moving too much")
        
        face_area_ratio = self.face_size / (frame.shape[0] * frame.shape[1])
        if face_area_ratio < 0.02:
            score -= 0.2
            self.distraction_reasons.append("Too far from camera")
        
        self.focus_score = max(0.0, min(1.0, score))
        
        return self.focus_score
    
    def get_status(self):
        return {
            "face_detected": self.face_detected,
            "face_position": self.face_position,
            "gaze_direction": self.gaze_direction,
            "head_movement": self.head_movement,
            "focus_score": self.focus_score,
            "distraction_reasons": self.distraction_reasons.copy()
        }
    
    def draw_visualization(self, frame):
        if frame is None:
            return frame
        
        if self.face_detected and self.last_face_position:
            x, y = self.last_face_position
            face_rect = cv2.Rect(x, y, int(np.sqrt(self.face_size)), int(np.sqrt(self.face_size)))
            cv2.rectangle(frame, (x, y), (x + face_rect.width, y + face_rect.height), (0, 255, 0), 2)
            
            status_text = f"Focus: {self.focus_score:.2f}"
            if self.focus_score < 0.5:
                color = (0, 0, 255)
            elif self.focus_score < 0.7:
                color = (0, 255, 255)
            else:
                color = (0, 255, 0)
            
            cv2.putText(frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
            cv2.putText(frame, f"Gaze: {self.gaze_direction}", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)
        
        return frame


if __name__ == "__main__":
    monitor = VisualMonitor()
    
    if monitor.start():
        print("Visual monitor started. Press 'q' to quit.")
        
        while True:
            frame = monitor.capture_frame()
            if frame is None:
                break
            
            monitor.analyze_focus(frame)
            status = monitor.get_status()
            
            vis_frame = monitor.draw_visualization(frame.copy())
            cv2.imshow("Visual Monitor", vis_frame)
            
            print(f"Focus Score: {status['focus_score']:.2f}, Reasons: {status['distraction_reasons']}")
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        
        monitor.stop()
        cv2.destroyAllWindows()
    else:
        print("Failed to start visual monitor.")
