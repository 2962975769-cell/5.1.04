import os
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from config import Config, init_data_dirs


class HeatmapVisualizer:
    def __init__(self):
        init_data_dirs()
        self.heatmap_dir = Config.HEATMAP_DIR
        os.makedirs(self.heatmap_dir, exist_ok=True)
        
        sns.set_style("whitegrid")
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False
    
    def generate_daily_heatmap(self, focus_samples, date=None):
        if date is None:
            date = datetime.now().date()
        
        if not focus_samples:
            return None
        
        hourly_data = np.zeros(24)
        hourly_counts = np.zeros(24)
        
        for sample in focus_samples:
            try:
                if isinstance(sample['timestamp'], str):
                    ts = datetime.fromisoformat(sample['timestamp'])
                else:
                    ts = sample['timestamp']
                
                if ts.date() != date:
                    continue
                
                hour = ts.hour
                hourly_data[hour] += sample['focus_score']
                hourly_counts[hour] += 1
            except:
                continue
        
        for i in range(24):
            if hourly_counts[i] > 0:
                hourly_data[i] /= hourly_counts[i]
            else:
                hourly_data[i] = np.nan
        
        data_matrix = hourly_data.reshape(1, 24)
        
        fig, ax = plt.subplots(figsize=(16, 3))
        
        cmap = sns.diverging_palette(10, 130, as_cmap=True)
        mask = np.isnan(data_matrix)
        
        sns.heatmap(
            data_matrix,
            ax=ax,
            cmap=cmap,
            vmin=0,
            vmax=1,
            mask=mask,
            cbar_kws={'label': '专注度', 'shrink': 0.8},
            annot=True,
            fmt='.2f',
            annot_kws={'size': 9},
            linewidths=0.5,
            linecolor='white'
        )
        
        ax.set_yticks([0.5])
        ax.set_yticklabels(['专注度'])
        
        hour_labels = [f'{i}:00' for i in range(24)]
        ax.set_xticks(np.arange(24) + 0.5)
        ax.set_xticklabels(hour_labels, rotation=45, ha='right')
        
        ax.set_title(f'{date.strftime("%Y-%m-%d")} 专注力热力图', fontsize=14, fontweight='bold', pad=20)
        
        plt.tight_layout()
        
        filename = f'daily_heatmap_{date.strftime("%Y%m%d")}.png'
        filepath = os.path.join(self.heatmap_dir, filename)
        plt.savefig(filepath, dpi=150, bbox_inches='tight')
        plt.close()
        
        return filepath
    
    def generate_weekly_heatmap(self, focus_samples, end_date=None):
        if end_date is None:
            end_date = datetime.now().date()
        
        start_date = end_date - timedelta(days=6)
        
        if not focus_samples:
            return None
        
        data_matrix = np.full((7, 24), np.nan)
        
        day_names = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
        
        for sample in focus_samples:
            try:
                if isinstance(sample['timestamp'], str):
                    ts = datetime.fromisoformat(sample['timestamp'])
                else:
                    ts = sample['timestamp']
                
                sample_date = ts.date()
                if sample_date < start_date or sample_date > end_date:
                    continue
                
                day_offset = (sample_date - start_date).days
                hour = ts.hour
                
                if 0 <= day_offset < 7:
                    if np.isnan(data_matrix[day_offset, hour]):
                        data_matrix[day_offset, hour] = sample['focus_score']
                    else:
                        data_matrix[day_offset, hour] = (data_matrix[day_offset, hour] + sample['focus_score']) / 2
            except:
                continue
        
        fig, ax = plt.subplots(figsize=(16, 8))
        
        cmap = sns.diverging_palette(10, 130, as_cmap=True)
        mask = np.isnan(data_matrix)
        
        sns.heatmap(
            data_matrix,
            ax=ax,
            cmap=cmap,
            vmin=0,
            vmax=1,
            mask=mask,
            cbar_kws={'label': '专注度', 'shrink': 0.8},
            annot=False,
            linewidths=0.2,
            linecolor='white'
        )
        
        ax.set_yticks(np.arange(7) + 0.5)
        ax.set_yticklabels(day_names, rotation=0)
        
        hour_labels = [f'{i}:00' if i % 2 == 0 else '' for i in range(24)]
        ax.set_xticks(np.arange(24) + 0.5)
        ax.set_xticklabels(hour_labels, rotation=45, ha='right')
        
        ax.set_title(
            f'{start_date.strftime("%Y-%m-%d")} ~ {end_date.strftime("%Y-%m-%d")} 周专注热力图',
            fontsize=14, fontweight='bold', pad=20
        )
        
        plt.tight_layout()
        
        filename = f'weekly_heatmap_{end_date.strftime("%Y%m%d")}.png'
        filepath = os.path.join(self.heatmap_dir, filename)
        plt.savefig(filepath, dpi=150, bbox_inches='tight')
        plt.close()
        
        return filepath
    
    def generate_focus_trend(self, focus_samples, days=7):
        if not focus_samples:
            return None
        
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=days - 1)
        
        daily_avg = {}
        for sample in focus_samples:
            try:
                if isinstance(sample['timestamp'], str):
                    ts = datetime.fromisoformat(sample['timestamp'])
                else:
                    ts = sample['timestamp']
                
                sample_date = ts.date()
                if sample_date < start_date or sample_date > end_date:
                    continue
                
                date_key = sample_date.strftime('%Y-%m-%d')
                if date_key not in daily_avg:
                    daily_avg[date_key] = {'sum': 0, 'count': 0}
                daily_avg[date_key]['sum'] += sample['focus_score']
                daily_avg[date_key]['count'] += 1
            except:
                continue
        
        dates = []
        avg_focus = []
        current_date = start_date
        while current_date <= end_date:
            date_key = current_date.strftime('%Y-%m-%d')
            dates.append(date_key)
            if date_key in daily_avg and daily_avg[date_key]['count'] > 0:
                avg_focus.append(daily_avg[date_key]['sum'] / daily_avg[date_key]['count'])
            else:
                avg_focus.append(None)
            current_date += timedelta(days=1)
        
        fig, ax = plt.subplots(figsize=(12, 6))
        
        valid_dates = [d for d, f in zip(dates, avg_focus) if f is not None]
        valid_focus = [f for f in avg_focus if f is not None]
        
        if valid_dates:
            x_positions = [dates.index(d) for d in valid_dates]
            
            ax.plot(x_positions, valid_focus, 'o-', color='#3498db', linewidth=2, markersize=8)
            ax.fill_between(x_positions, valid_focus, alpha=0.3, color='#3498db')
            
            ax.axhline(y=0.5, color='gray', linestyle='--', alpha=0.5, label='基准线')
            ax.axhline(y=np.mean(valid_focus) if valid_focus else 0.5, 
                       color='#e74c3c', linestyle='-', alpha=0.7, label='平均值')
        
        ax.set_ylim(0, 1.05)
        ax.set_xlim(-0.5, len(dates) - 0.5)
        
        ax.set_xticks(range(len(dates)))
        ax.set_xticklabels([d[5:] for d in dates], rotation=45, ha='right')
        
        ax.set_ylabel('平均专注度', fontsize=12)
        ax.set_xlabel('日期', fontsize=12)
        ax.set_title(f'近{days}天专注度趋势', fontsize=14, fontweight='bold', pad=20)
        ax.legend(loc='best')
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        
        filename = f'focus_trend_{days}days_{end_date.strftime("%Y%m%d")}.png'
        filepath = os.path.join(self.heatmap_dir, filename)
        plt.savefig(filepath, dpi=150, bbox_inches='tight')
        plt.close()
        
        return filepath
    
    def generate_session_summary(self, session_history):
        if not session_history:
            return None
        
        work_sessions = [s for s in session_history if s['type'] == 'work']
        
        if not work_sessions:
            return None
        
        avg_focus_list = [s['avg_focus'] for s in work_sessions]
        durations = [s['duration'] / 60 for s in work_sessions]
        distractions = [s['distraction_count'] for s in work_sessions]
        
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        
        ax1 = axes[0, 0]
        ax1.hist(avg_focus_list, bins=10, range=(0, 1), color='#3498db', edgecolor='white', alpha=0.7)
        ax1.axvline(x=np.mean(avg_focus_list), color='#e74c3c', linestyle='--', linewidth=2,
                   label=f'平均: {np.mean(avg_focus_list):.2f}')
        ax1.set_xlabel('专注度分数')
        ax1.set_ylabel('会话数量')
        ax1.set_title('专注度分布', fontweight='bold')
        ax1.legend()
        ax1.set_xlim(0, 1)
        
        ax2 = axes[0, 1]
        session_numbers = range(1, len(durations) + 1)
        ax2.scatter(session_numbers, avg_focus_list, s=[d * 2 for d in durations],
                   c=avg_focus_list, cmap='RdYlGn', vmin=0, vmax=1, alpha=0.7, edgecolors='black')
        ax2.set_xlabel('会话序号')
        ax2.set_ylabel('平均专注度')
        ax2.set_title('工作会话专注度 (点大小=时长)', fontweight='bold')
        ax2.set_ylim(0, 1.05)
        
        ax3 = axes[1, 0]
        distraction_bins = range(0, max(distractions) + 2)
        ax3.hist(distractions, bins=distraction_bins, color='#e74c3c', edgecolor='white', alpha=0.7)
        ax3.set_xlabel('分心次数')
        ax3.set_ylabel('会话数量')
        ax3.set_title('分心绪率分布', fontweight='bold')
        
        ax4 = axes[1, 1]
        if len(work_sessions) > 0:
            labels = ['高专注 (>0.8)', '中等专注 (0.5-0.8)', '低专注 (<0.5)']
            counts = [
                sum(1 for f in avg_focus_list if f > 0.8),
                sum(1 for f in avg_focus_list if 0.5 <= f <= 0.8),
                sum(1 for f in avg_focus_list if f < 0.5)
            ]
            colors = ['#2ecc71', '#f1c40f', '#e74c3c']
            
            wedges, texts, autotexts = ax4.pie(
                counts, labels=labels, colors=colors, autopct='%1.1f%%',
                startangle=90, shadow=True
            )
            ax4.set_title('专注等级占比', fontweight='bold')
        
        plt.tight_layout()
        
        filename = f'session_summary_{datetime.now().strftime("%Y%m%d_%H%M%S")}.png'
        filepath = os.path.join(self.heatmap_dir, filename)
        plt.savefig(filepath, dpi=150, bbox_inches='tight')
        plt.close()
        
        return filepath
    
    def generate_all_reports(self, focus_samples, session_history):
        reports = {}
        
        daily_path = self.generate_daily_heatmap(focus_samples)
        if daily_path:
            reports['daily_heatmap'] = daily_path
        
        weekly_path = self.generate_weekly_heatmap(focus_samples)
        if weekly_path:
            reports['weekly_heatmap'] = weekly_path
        
        trend_path = self.generate_focus_trend(focus_samples, days=7)
        if trend_path:
            reports['focus_trend'] = trend_path
        
        summary_path = self.generate_session_summary(session_history)
        if summary_path:
            reports['session_summary'] = summary_path
        
        return reports


if __name__ == "__main__":
    import random
    
    visualizer = HeatmapVisualizer()
    
    print("Generating test data...")
    test_samples = []
    base_date = datetime.now()
    
    for day_offset in range(7):
        for hour in range(8, 20):
            for minute in range(0, 60, 15):
                ts = base_date - timedelta(days=day_offset, hours=23-hour, minutes=minute)
                focus = min(1.0, max(0.0, 0.5 + random.uniform(-0.3, 0.3)))
                
                if 9 <= hour <= 11 or 14 <= hour <= 16:
                    focus = min(1.0, focus + 0.3)
                elif hour == 12:
                    focus = max(0.0, focus - 0.2)
                
                test_samples.append({
                    'timestamp': ts.isoformat(),
                    'focus_score': focus
                })
    
    test_sessions = []
    for i in range(10):
        test_sessions.append({
            'type': 'work',
            'duration': 25 * 60 + random.randint(-5, 5) * 60,
            'avg_focus': 0.5 + random.uniform(-0.3, 0.4),
            'distraction_count': random.randint(0, 8)
        })
    
    print("Generating reports...")
    reports = visualizer.generate_all_reports(test_samples, test_sessions)
    
    print("\nGenerated reports:")
    for name, path in reports.items():
        print(f"  {name}: {path}")
    
    print("\nVisualizer test complete!")
