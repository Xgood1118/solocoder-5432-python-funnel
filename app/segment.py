import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict

from app.config import (
    FUNNEL_STEPS, FUNNEL_STEP_NAMES,
    CHANNELS, DEVICES, USER_TYPES, TIME_WINDOWS,
    ACTIVATION_EVENT
)
from app import storage
from app.funnel import calculate_funnel, _build_user_funnel_df


def _build_base_dfs():
    events_df = pd.DataFrame(storage.events)
    users_df = pd.DataFrame(list(storage.users.values()))
    orders_df = pd.DataFrame(list(storage.orders.values()))
    trials_df = pd.DataFrame(list(storage.trials.values()))
    return events_df, users_df, orders_df, trials_df


def segment_by_channel():
    events_df, users_df, orders_df, trials_df = _build_base_dfs()

    results = {}
    for channel in CHANNELS:
        ch_users = users_df[users_df['channel'] == channel]
        ch_events = events_df[events_df['channel'] == channel]
        ch_orders = orders_df[orders_df['user_id'].isin(ch_users['user_id'])] if not orders_df.empty else orders_df
        ch_trials = trials_df[trials_df['user_id'].isin(ch_users['user_id'])] if not trials_df.empty else trials_df

        if len(ch_users) == 0 and len(ch_events) == 0:
            continue

        funnel_result = calculate_funnel(ch_users, ch_events, ch_orders, ch_trials)
        results[channel] = funnel_result

    return results


def segment_by_device():
    events_df, users_df, orders_df, trials_df = _build_base_dfs()

    results = {}
    for device in DEVICES:
        dev_users = users_df[users_df['device'] == device]
        dev_events = events_df[events_df['device'] == device]
        dev_orders = orders_df[orders_df['user_id'].isin(dev_users['user_id'])] if not orders_df.empty else orders_df
        dev_trials = trials_df[trials_df['user_id'].isin(dev_users['user_id'])] if not trials_df.empty else trials_df

        if len(dev_users) == 0 and len(dev_events) == 0:
            continue

        funnel_result = calculate_funnel(dev_users, dev_events, dev_orders, dev_trials)
        results[device] = funnel_result

    return results


def segment_by_user_type():
    events_df, users_df, orders_df, trials_df = _build_base_dfs()

    results = {}
    for utype in USER_TYPES:
        ut_users = users_df[users_df['user_type'] == utype]
        ut_events = events_df[events_df['user_id'].isin(ut_users['user_id'])] if not events_df.empty else events_df
        ut_orders = orders_df[orders_df['user_id'].isin(ut_users['user_id'])] if not orders_df.empty else orders_df
        ut_trials = trials_df[trials_df['user_id'].isin(ut_users['user_id'])] if not trials_df.empty else trials_df

        if len(ut_users) == 0:
            continue

        funnel_result = calculate_funnel(ut_users, ut_events, ut_orders, ut_trials)
        results[utype] = funnel_result

    return results


def segment_by_time_window(window='7日'):
    if window not in TIME_WINDOWS:
        raise ValueError(f'Invalid time window: {window}. Must be one of {TIME_WINDOWS}')

    events_df, users_df, orders_df, trials_df = _build_base_dfs()

    now = datetime.now().timestamp()
    window_map = {
        '首日': 1,
        '7日': 7,
        '30日': 30,
        '90日': 90,
    }
    days = window_map.get(window, 7)
    cutoff = now - days * 86400

    tw_users = users_df[users_df['register_time'] >= cutoff]
    tw_events = events_df[events_df['event_time'] >= cutoff]
    tw_orders = orders_df[orders_df['pay_time'] >= cutoff] if not orders_df.empty else orders_df
    tw_trials = trials_df[trials_df['start_time'] >= cutoff] if not trials_df.empty else trials_df

    return calculate_funnel(tw_users, tw_events, tw_orders, tw_trials)


def segment_by_all_windows():
    results = {}
    for window in TIME_WINDOWS:
        results[window] = segment_by_time_window(window)
    return results


def segment_all():
    return {
        'channel': segment_by_channel(),
        'device': segment_by_device(),
        'user_type': segment_by_user_type(),
        'time_window': segment_by_all_windows(),
    }


def compare_dimensions(dimension='channel', metric='pay'):
    valid_dimensions = {'channel', 'device', 'user_type', 'time_window'}
    valid_metrics = set(FUNNEL_STEPS)

    if dimension not in valid_dimensions:
        raise ValueError(f'Invalid dimension: {dimension}. Must be one of {sorted(valid_dimensions)}')
    if metric not in valid_metrics:
        raise ValueError(f'Invalid metric: {metric}. Must be one of {sorted(valid_metrics)}')

    if dimension == 'channel':
        data = segment_by_channel()
    elif dimension == 'device':
        data = segment_by_device()
    elif dimension == 'user_type':
        data = segment_by_user_type()
    elif dimension == 'time_window':
        data = segment_by_all_windows()
    else:
        return {}

    comparison = []
    for name, funnel_data in data.items():
        funnel_steps = funnel_data['funnel']
        target_step = next((s for s in funnel_steps if s['step'] == metric), None)
        comparison.append({
            'segment': name,
            'metric_step': metric,
            'count': target_step['count'] if target_step else 0,
            'conversion_rate': target_step['conversion_rate'] if target_step else 0,
            'overall_rate': target_step['overall_rate'] if target_step else 0,
            'total_users': funnel_data['total_users'],
        })

    comparison.sort(key=lambda x: x['conversion_rate'], reverse=True)
    return comparison
