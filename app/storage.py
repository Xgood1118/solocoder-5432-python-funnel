from datetime import datetime
from collections import defaultdict
import threading

_lock = threading.Lock()

users = {}
orders = {}
events = []
trials = {}
referrals = {}
funnel_legacy = {}
report_tasks = {}

device_user_map = {}
anonymous_ids = set()

user_event_streams = defaultdict(list)

alert_history = []

scheduler = None


def get_user_by_id(user_id):
    return users.get(user_id)


def get_order_by_id(order_id):
    return orders.get(order_id)


def add_user(user_id, user_data):
    with _lock:
        users[user_id] = user_data


def add_order(order_id, order_data):
    with _lock:
        orders[order_id] = order_data


def add_event(event_data):
    with _lock:
        events.append(event_data)


def add_trial(trial_id, trial_data):
    with _lock:
        trials[trial_id] = trial_data


def add_referral(referral_id, referral_data):
    with _lock:
        referrals[referral_id] = referral_data


def save_funnel_legacy(version, data):
    with _lock:
        funnel_legacy[version] = data


def add_report_task(task_id, task_data):
    with _lock:
        report_tasks[task_id] = task_data


def update_report_task(task_id, **kwargs):
    with _lock:
        if task_id in report_tasks:
            report_tasks[task_id].update(kwargs)


def get_report_task(task_id):
    return report_tasks.get(task_id)


def add_alert(alert_data):
    with _lock:
        alert_history.append(alert_data)


def get_recent_alerts(hours=24):
    cutoff = datetime.now().timestamp() - hours * 3600
    return [a for a in alert_history if a.get('timestamp', 0) > cutoff]


def build_event_streams():
    streams = defaultdict(list)
    for evt in events:
        uid = evt.get('user_id') or evt.get('device_id')
        if uid:
            streams[uid].append(evt)
    for uid in streams:
        streams[uid].sort(key=lambda x: x['event_time'])
    user_event_streams.clear()
    user_event_streams.update(streams)
    return streams
