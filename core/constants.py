from typing import Dict, Any
from dataclasses import dataclass, field
from enum import Enum


class DurationConstraints:
    MIN_WORK_MINUTES = 15
    MAX_WORK_MINUTES = 45
    MIN_BREAK_MINUTES = 3
    MAX_BREAK_MINUTES = 10
    
    DEFAULT_WORK_MINUTES = 25
    DEFAULT_BREAK_MINUTES = 5


class FocusThresholds:
    FOCUS_HIGH = 0.8
    FOCUS_MEDIUM = 0.6
    FOCUS_LOW = 0.4
    FOCUS_CRITICAL = 0.3
    
    VISUAL_DISTRACTION_DECAY = 0.3
    HEAD_MOVEMENT_THRESHOLD = 0.5
    FACE_AREA_RATIO_THRESHOLD = 0.02


class NoiseThresholds:
    NOISE_HIGH = 0.5
    NOISE_MEDIUM = 0.3
    NOISE_LOW = 0.1
    
    NOISE_IMPACT_FACTOR = 0.3
    CALIBRATION_DURATION_SECONDS = 3.0


class ShieldLevels:
    LEVEL_NONE = 0
    LEVEL_NOTIFICATION = 1
    LEVEL_OVERLAY = 2
    
    SHIELD_TRIGGER_LOW = 0.6
    SHIELD_TRIGGER_HIGH = 0.4
    
    NOTIFICATION_COOLDOWN_SECONDS = 3.0
    OVERLAY_ALPHA = 0.7
    NOTIFICATION_ALPHA = 0.9


class TimingIntervals:
    VISUAL_CHECK_INTERVAL_MS = 1000
    AUDIO_CHECK_INTERVAL_MS = 500
    MONITORING_LOOP_INTERVAL_MS = 500
    UI_UPDATE_INTERVAL_MS = 100
    
    TIMER_TICK_INTERVAL_MS = 1000
    
    FOCUS_HISTORY_MAX_LENGTH = 1000
    VOLUME_HISTORY_MAX_LENGTH = 100
    
    STATUS_LOG_MAX_LINES = 50


class AudioConfig:
    FORMAT = None
    CHANNELS = 1
    RATE = 44100
    CHUNK = 1024
    SAMPLE_WIDTH = 2


class VisualConfig:
    FACE_SCALE_FACTOR = 1.1
    FACE_MIN_NEIGHBORS = 5
    FACE_MIN_SIZE = (60, 60)
    
    GAZE_DEVIATION_LEFT = -0.3
    GAZE_DEVIATION_RIGHT = 0.3
    
    COLOR_GREEN = (0, 255, 0)
    COLOR_YELLOW = (0, 255, 255)
    COLOR_RED = (0, 0, 255)
    COLOR_WHITE = (255, 255, 255)


class WindowDimensions:
    MAIN_WIDTH = 900
    MAIN_HEIGHT = 700
    
    NOTIFICATION_WIDTH = 400
    NOTIFICATION_HEIGHT = 150
    NOTIFICATION_MARGIN = 20
    
    TIMER_FONT_SIZE_LARGE = 48
    TIMER_FONT_SIZE_SMALL = 12
    STATUS_FONT_SIZE = 10
    LABEL_FONT_SIZE = 9


class ColorPalette:
    BG_PRIMARY = "#2c3e50"
    BG_SECONDARY = "#34495e"
    BG_ACCENT = "#3498db"
    
    TEXT_PRIMARY = "#ecf0f1"
    TEXT_SECONDARY = "#95a5a6"
    TEXT_HIGHLIGHT = "#3498db"
    
    FOCUS_HIGH = "#2ecc71"
    FOCUS_MEDIUM = "#f1c40f"
    FOCUS_LOW = "#e74c3c"
    
    SUCCESS = "#2ecc71"
    WARNING = "#f1c40f"
    ERROR = "#e74c3c"
    INFO = "#3498db"


class FlowAlgorithmParams:
    ADJUSTMENT_INCREMENT_MINUTES = 5
    
    BREAK_RATIO_HIGH_FOCUS = 0.20
    BREAK_RATIO_DEFAULT = 0.25
    BREAK_RATIO_LOW_FOCUS = 0.35
    
    RECENT_SESSIONS_COUNT = 5
    HISTORY_SESSIONS_FOR_CONSISTENCY = 10
    
    FLOW_SCORE_AVG_WEIGHT = 0.6
    FLOW_SCORE_CONSISTENCY_WEIGHT = 0.4
    
    DISTRACTION_THRESHOLD_MULTIPLIER = 2
    
    FOCUS_HISTORY_TRUNCATE_COUNT = 500
    
    DURATION_ADJUSTMENT_THRESHOLD_SECONDS = 60
    
    MIN_SESSIONS_FOR_CONSISTENCY = 3
    DEFAULT_AVG_FOCUS = 0.5
    DEFAULT_CONSISTENCY_SCORE = 0.5
    DEFAULT_FLOW_SCORE = 0.5


class RecommendationThresholds:
    AVG_FOCUS_LOW = 0.5
    CONSISTENCY_LOW = 0.4
    FLOW_SCORE_HIGH = 0.8
    FLOW_SCORE_LOW = 0.3


class DataStorage:
    JSON_INDENT = 2
    DEFAULT_CSV_ENCODING = 'utf-8'


class FilePaths:
    DATA_DIR_NAME = "data"
    HEATMAP_DIR_NAME = "heatmaps"
    HISTORY_FILE_NAME = "focus_history.csv"
    SETTINGS_FILE_NAME = "flow_settings.json"
    
    DAILY_HEATMAP_PREFIX = "daily_heatmap_"
    WEEKLY_HEATMAP_PREFIX = "weekly_heatmap_"
    FOCUS_TREND_PREFIX = "focus_trend_"
    SESSION_SUMMARY_PREFIX = "session_summary_"


class UIConstants:
    WINDOW_TITLE = "基于行为感知的智能番茄工作法系统"
    
    BTN_START_WORK = "开始工作"
    BTN_START_BREAK = "开始休息"
    BTN_PAUSE = "暂停"
    BTN_RESUME = "继续"
    BTN_RESET = "重置"
    
    LABEL_READY = "准备开始"
    LABEL_PAUSED = " (已暂停)"
    
    MSG_SESSION_COMPLETE_WORK = "工作完成!"
    MSG_SESSION_COMPLETE_BREAK = "休息结束!"
    MSG_CALIBRATION_START = "开始麦克风校准..."
    MSG_CALIBRATION_QUIET = "请保持安静"
    MSG_REPORT_GENERATING = "正在生成报告..."


class HardwareDefaults:
    DEFAULT_CAMERA_INDEX = 0
    DEFAULT_MICROPHONE_INDEX = None
    
    BLUR_INTENSITY_DEFAULT = 50


class AppConfig:
    APP_NAME = "SmartPomodoro"
    VERSION = "2.0.0"
    
    ALERT_SOUND_ENABLED = True
    NOTIFICATION_ENABLED = True
    
    SAVE_HISTORY_ENABLED = True
    AUTO_LOAD_SETTINGS = True


DEFAULT_SESSION_DURATIONS: Dict[str, int] = {
    "work": DurationConstraints.DEFAULT_WORK_MINUTES * 60,
    "break": DurationConstraints.DEFAULT_BREAK_MINUTES * 60
}
