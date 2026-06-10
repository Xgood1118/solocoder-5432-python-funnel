import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict
import json

from app.config import (
    ANOMALY_THRESHOLD, ANOMALY_COOLDOWN_HOURS,
    FUNNEL_STEPS, FUNNEL_STEP_NAMES
)
from app import storage
from app.funnel import calculate_funnel


_history_funnel = []


def _get_daily_funnel_history(days=7):
    if not _history_funnel:
        _init_history()
    return _history_funnel[-days:]


def _init_history():
    now = datetime.now()
    for i in range(14, 0, -1):
        day = now - timedelta(days=i)
        base_factor = 1.0 + (random.random() - 0.5) * 0.1
        day_funnel = _generate_daily_funnel(base_factor)
        _history_funnel.append({
            'date': day.strftime('%Y-%m-%d'),
            'funnel': day_funnel,
        })


import random


def _generate_daily_funnel(factor=1.0):
    base = {
        'visit': int(1000 * factor),
        'register': int(500 * factor),
        'activate': int(300 * factor),
        'trial': int(200 * factor),
        'pay': int(80 * factor),
        'renew': int(40 * factor),
        'refer': int(20 * factor),
    }
    return base


def check_anomalies(current_funnel=None):
    if current_funnel is None:
        current = calculate_funnel()
        current_counts = {s['step']: s['count'] for s in current['funnel']}
    else:
        current_counts = {s['step']: s['count'] for s in current_funnel}

    history = _get_daily_funnel_history(days=7)
    if not history:
        return {'anomalies': [], 'is_anomalous': False}

    anomalies = []

    for step in FUNNEL_STEPS:
        if step not in current_counts:
            continue

        historical_counts = []
        for h in history:
            if step in h['funnel']:
                historical_counts.append(h['funnel'][step])

        if len(historical_counts) < 3:
            continue

        avg_history = np.mean(historical_counts)
        current_val = current_counts[step]

        if avg_history == 0:
            continue

        change_pct = (current_val - avg_history) / avg_history

        if change_pct <= -ANOMALY_THRESHOLD:
            severity = 'high' if change_pct <= -0.3 else 'medium'
            anomaly = {
                'step': step,
                'step_name': FUNNEL_STEP_NAMES.get(step, step),
                'current_value': int(current_val),
                'historical_average': round(avg_history, 2),
                'change_pct': round(change_pct * 100, 2),
                'severity': severity,
                'threshold': ANOMALY_THRESHOLD,
                'detected_at': datetime.now().isoformat(),
            }

            if _should_alert(step):
                anomaly['alert_sent'] = True
                _send_alert(anomaly)
            else:
                anomaly['alert_sent'] = False
                anomaly['alert_cooldown'] = True

            anomalies.append(anomaly)

    return {
        'anomalies': anomalies,
        'is_anomalous': len(anomalies) > 0,
        'historical_days': len(history),
        'threshold': ANOMALY_THRESHOLD,
    }


def _should_alert(step):
    recent_alerts = storage.get_recent_alerts(hours=ANOMALY_COOLDOWN_HOURS)
    for a in recent_alerts:
        if a.get('step') == step:
            return False
    return True


def _send_alert(anomaly):
    alert_data = {
        **anomaly,
        'timestamp': datetime.now().timestamp(),
        'message': f"【漏斗异常报警】{anomaly['step_name']}环节转化率下降 {abs(anomaly['change_pct'])}%，"
                   f"当前值 {anomaly['current_value']}，历史均值 {anomaly['historical_average']}",
        'target': 'growth_team',
    }
    storage.add_alert(alert_data)

    print(f"[ALERT] 推送到增长组群机器人: {alert_data['message']}")
    return True


def get_alert_history(hours=24):
    alerts = storage.get_recent_alerts(hours=hours)
    return {
        'alerts': alerts,
        'count': len(alerts),
        'time_window_hours': hours,
    }


def update_threshold(new_threshold):
    global ANOMALY_THRESHOLD
    ANOMALY_THRESHOLD = float(new_threshold)
    return {'threshold': ANOMALY_THRESHOLD}


def update_cooldown(hours):
    global ANOMALY_COOLDOWN_HOURS
    ANOMALY_COOLDOWN_HOURS = int(hours)
    return {'cooldown_hours': ANOMALY_COOLDOWN_HOURS}
