import os

class Config:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    
    DEFAULT_WORK_DURATION = 25 * 60
    DEFAULT_BREAK_DURATION = 5 * 60
    MIN_WORK_DURATION = 15 * 60
    MAX_WORK_DURATION = 45 * 60
    MIN_BREAK_DURATION = 3 * 60
    MAX_BREAK_DURATION = 10 * 60
    
    FOCUS_THRESHOLD = 0.6
    NOISE_THRESHOLD = 0.3
    
    CAMERA_INDEX = 0
    MICROPHONE_INDEX = None
    
    VISUAL_CHECK_INTERVAL = 1.0
    AUDIO_CHECK_INTERVAL = 0.5
    
    DATA_DIR = os.path.join(BASE_DIR, "data")
    HISTORY_FILE = os.path.join(DATA_DIR, "focus_history.csv")
    HEATMAP_DIR = os.path.join(DATA_DIR, "heatmaps")
    
    FACE_CASCADE_PATH = None
    LANDMARK_MODEL_PATH = None
    
    BLUR_INTENSITY = 50
    
    ALERT_SOUND = True
    NOTIFICATION = True

def init_data_dirs():
    os.makedirs(Config.DATA_DIR, exist_ok=True)
    os.makedirs(Config.HEATMAP_DIR, exist_ok=True)

if __name__ == "__main__":
    init_data_dirs()
    print("Data directories initialized successfully!")
