import os
import json
import pandas as pd
from datetime import datetime, timedelta
from config import Config, init_data_dirs


class FlowAlgorithm:
    def __init__(self):
        init_data_dirs()
        
        self.current_work_duration = Config.DEFAULT_WORK_DURATION
        self.current_break_duration = Config.DEFAULT_BREAK_DURATION
        
        self.min_work = Config.MIN_WORK_DURATION
        self.max_work = Config.MAX_WORK_DURATION
        self.min_break = Config.MIN_BREAK_DURATION
        self.max_break = Config.MAX_BREAK_DURATION
        
        self.focus_history = []
        self.session_history = []
        
        self.focus_threshold = Config.FOCUS_THRESHOLD
        
        self.flow_score = 0.0
        self.average_focus = 0.5
        self.consistency_score = 0.5
        
        self._load_history()
    
    def _load_history(self):
        if os.path.exists(Config.HISTORY_FILE):
            try:
                df = pd.read_csv(Config.HISTORY_FILE)
                if not df.empty:
                    for _, row in df.iterrows():
                        self.session_history.append({
                            'timestamp': row.get('timestamp', ''),
                            'type': row.get('type', 'work'),
                            'duration': row.get('duration', 0),
                            'avg_focus': row.get('avg_focus', 0.5),
                            'distraction_count': row.get('distraction_count', 0)
                        })
            except Exception as e:
                print(f"Error loading history: {e}")
        
        settings_path = os.path.join(Config.DATA_DIR, 'flow_settings.json')
        if os.path.exists(settings_path):
            try:
                with open(settings_path, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                    self.current_work_duration = settings.get('work_duration', self.current_work_duration)
                    self.current_break_duration = settings.get('break_duration', self.current_break_duration)
            except Exception as e:
                print(f"Error loading settings: {e}")
    
    def _save_settings(self):
        settings_path = os.path.join(Config.DATA_DIR, 'flow_settings.json')
        try:
            with open(settings_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'work_duration': self.current_work_duration,
                    'break_duration': self.current_break_duration
                }, f, indent=2)
        except Exception as e:
            print(f"Error saving settings: {e}")
    
    def add_focus_sample(self, focus_score, timestamp=None):
        if timestamp is None:
            timestamp = datetime.now().isoformat()
        
        self.focus_history.append({
            'timestamp': timestamp,
            'focus_score': focus_score
        })
        
        if len(self.focus_history) > 1000:
            self.focus_history = self.focus_history[-500:]
    
    def record_session(self, session_type, duration, avg_focus, distraction_count=0):
        session = {
            'timestamp': datetime.now().isoformat(),
            'type': session_type,
            'duration': duration,
            'avg_focus': avg_focus,
            'distraction_count': distraction_count
        }
        
        self.session_history.append(session)
        
        try:
            df = pd.DataFrame([session])
            if not os.path.exists(Config.HISTORY_FILE):
                df.to_csv(Config.HISTORY_FILE, index=False, mode='w')
            else:
                df.to_csv(Config.HISTORY_FILE, index=False, mode='a', header=False)
        except Exception as e:
            print(f"Error saving session: {e}")
    
    def calculate_metrics(self):
        if len(self.session_history) == 0:
            self.average_focus = 0.5
            self.consistency_score = 0.5
            self.flow_score = 0.5
            return
        
        work_sessions = [s for s in self.session_history if s['type'] == 'work']
        
        if len(work_sessions) > 0:
            self.average_focus = sum(s['avg_focus'] for s in work_sessions) / len(work_sessions)
            
            if len(work_sessions) >= 3:
                recent = work_sessions[-10:]
                focus_values = [s['avg_focus'] for s in recent]
                if len(focus_values) > 1:
                    variance = sum((x - self.average_focus) ** 2 for x in focus_values) / len(focus_values)
                    self.consistency_score = max(0, 1 - variance * 2)
                else:
                    self.consistency_score = 0.5
            else:
                self.consistency_score = 0.5
            
            self.flow_score = (self.average_focus * 0.6 + self.consistency_score * 0.4)
        else:
            self.average_focus = 0.5
            self.consistency_score = 0.5
            self.flow_score = 0.5
    
    def adjust_durations(self):
        self.calculate_metrics()
        
        work_sessions = [s for s in self.session_history if s['type'] == 'work']
        if len(work_sessions) == 0:
            return self.current_work_duration, self.current_break_duration
        
        recent_sessions = work_sessions[-5:]
        if len(recent_sessions) == 0:
            return self.current_work_duration, self.current_break_duration
        
        recent_avg_focus = sum(s['avg_focus'] for s in recent_sessions) / len(recent_sessions)
        recent_distractions = sum(s['distraction_count'] for s in recent_sessions)
        
        adjustment_factor = 0
        if recent_avg_focus >= 0.8:
            adjustment_factor = 1
        elif recent_avg_focus >= 0.6:
            adjustment_factor = 0.5
        elif recent_avg_focus < 0.4:
            adjustment_factor = -1
        else:
            adjustment_factor = -0.5
        
        if recent_distractions > len(recent_sessions) * 2:
            adjustment_factor -= 0.5
        
        base_work = Config.DEFAULT_WORK_DURATION
        work_delta = int(adjustment_factor * 5 * 60)
        
        new_work_duration = base_work + work_delta
        new_work_duration = max(self.min_work, min(self.max_work, new_work_duration))
        
        break_ratio = 0.25
        if recent_avg_focus >= 0.8:
            break_ratio = 0.2
        elif recent_avg_focus < 0.4:
            break_ratio = 0.35
        
        new_break_duration = int(new_work_duration * break_ratio)
        new_break_duration = max(self.min_break, min(self.max_break, new_break_duration))
        
        if abs(new_work_duration - self.current_work_duration) >= 60:
            self.current_work_duration = new_work_duration
            self.current_break_duration = new_break_duration
            self._save_settings()
        
        return self.current_work_duration, self.current_break_duration
    
    def get_current_durations(self):
        return self.current_work_duration, self.current_break_duration
    
    def get_recommendations(self):
        self.calculate_metrics()
        
        recommendations = []
        
        if self.average_focus < 0.5:
            recommendations.append("建议缩短工作时间段，增加休息频率")
        
        if self.consistency_score < 0.4:
            recommendations.append("专注度波动较大，建议在更安静的环境中工作")
        
        if self.flow_score > 0.8:
            recommendations.append("当前状态很好！可以考虑延长工作时间")
        elif self.flow_score < 0.3:
            recommendations.append("建议先休息一段时间，调整状态后再工作")
        
        return recommendations
    
    def get_statistics(self):
        work_sessions = [s for s in self.session_history if s['type'] == 'work']
        total_work_time = sum(s['duration'] for s in work_sessions)
        total_sessions = len(work_sessions)
        
        today = datetime.now().date()
        today_sessions = []
        for s in work_sessions:
            try:
                session_date = datetime.fromisoformat(s['timestamp']).date()
                if session_date == today:
                    today_sessions.append(s)
            except:
                continue
        
        return {
            'total_work_minutes': total_work_time / 60,
            'total_sessions': total_sessions,
            'today_work_minutes': sum(s['duration'] for s in today_sessions) / 60,
            'today_sessions': len(today_sessions),
            'average_focus': self.average_focus,
            'consistency_score': self.consistency_score,
            'flow_score': self.flow_score,
            'current_work_duration': self.current_work_duration,
            'current_break_duration': self.current_break_duration
        }


if __name__ == "__main__":
    flow = FlowAlgorithm()
    
    print("Testing Flow Algorithm...")
    print(f"Initial durations: Work={flow.current_work_duration/60}min, Break={flow.current_break_duration/60}min")
    
    for i in range(10):
        flow.record_session('work', 25*60, 0.7 + i*0.02, i)
        flow.record_session('break', 5*60, 0.5, 0)
    
    work, break_time = flow.adjust_durations()
    print(f"After adjustment: Work={work/60}min, Break={break_time/60}min")
    
    stats = flow.get_statistics()
    print(f"\nStatistics:")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    
    recommendations = flow.get_recommendations()
    print(f"\nRecommendations:")
    for rec in recommendations:
        print(f"  - {rec}")
