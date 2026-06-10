import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict

from app import storage


def _get_week_start(timestamp):
    dt = datetime.fromtimestamp(timestamp)
    start = dt - timedelta(days=dt.weekday())
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.timestamp()


def _get_week_label(timestamp):
    dt = datetime.fromtimestamp(timestamp)
    start = dt - timedelta(days=dt.weekday())
    return start.strftime('%Y-W%W')


def cohort_analysis(weeks=12):
    users = list(storage.users.values())
    events = storage.events

    if not users:
        return {'cohorts': [], 'retention_matrix': [], 'total_users': 0}

    user_register = {}
    for u in users:
        user_register[u['user_id']] = u['register_time']

    cohort_users = defaultdict(list)
    for uid, reg_time in user_register.items():
        week = _get_week_label(reg_time)
        cohort_users[week].append(uid)

    cohort_weeks = sorted(cohort_users.keys())

    user_active_weeks = defaultdict(set)
    for evt in events:
        uid = evt.get('user_id')
        if uid and uid in user_register:
            week = _get_week_label(evt['event_time'])
            user_active_weeks[uid].add(week)

    retention_matrix = []
    for cohort_week in cohort_weeks:
        cohort_size = len(cohort_users[cohort_week])
        if cohort_size == 0:
            continue

        row = {
            'cohort_week': cohort_week,
            'cohort_size': cohort_size,
        }

        cohort_start_dt = datetime.strptime(cohort_week + '-1', '%Y-W%W-%w')
        cohort_start_ts = cohort_start_dt.timestamp()

        for w in range(weeks + 1):
            week_ts = cohort_start_ts + w * 7 * 86400
            week_label = _get_week_label(week_ts)

            active_count = 0
            for uid in cohort_users[cohort_week]:
                if week_label in user_active_weeks[uid]:
                    active_count += 1

            retention_rate = active_count / cohort_size if cohort_size > 0 else 0
            row[f'week_{w}'] = {
                'active_users': active_count,
                'retention_rate': round(retention_rate, 4),
            }

        retention_matrix.append(row)

    return {
        'cohort_weeks': cohort_weeks,
        'retention_matrix': retention_matrix,
        'total_cohorts': len(cohort_weeks),
        'weeks_analyzed': weeks,
        'total_users': len(users),
    }


def cohort_summary():
    data = cohort_analysis()
    matrix = data['retention_matrix']

    if not matrix:
        return {}

    avg_retention = {}
    for w in range(1, 13):
        rates = []
        for row in matrix:
            key = f'week_{w}'
            if key in row:
                rates.append(row[key]['retention_rate'])
        if rates:
            avg_retention[f'week_{w}'] = round(sum(rates) / len(rates), 4)

    return {
        'total_cohorts': data['total_cohorts'],
        'average_retention': avg_retention,
        'latest_cohort': matrix[-1]['cohort_week'] if matrix else None,
        'earliest_cohort': matrix[0]['cohort_week'] if matrix else None,
    }
