import pandas as pd
import numpy as np
from datetime import datetime
from collections import defaultdict

from app.config import (
    FUNNEL_STEPS, FUNNEL_STEP_NAMES,
    ACTIVATION_EVENT, DEVICE_MERGE_WINDOW_DAYS
)
from app import storage

_funnel_cache = None
_cache_key = None


def _get_cache_key():
    return (len(storage.users), len(storage.events), len(storage.orders), len(storage.trials), len(storage.referrals))


def _build_user_funnel_df(users_df=None, events_df=None, orders_df=None, trials_df=None):
    global _funnel_cache, _cache_key

    if users_df is None and events_df is None and orders_df is None and trials_df is None:
        key = _get_cache_key()
        if _funnel_cache is not None and _cache_key == key:
            return _funnel_cache.copy()

    if events_df is None:
        events_df = pd.DataFrame(storage.events)
    if users_df is None:
        users_df = pd.DataFrame(list(storage.users.values()))
    if orders_df is None:
        orders_df = pd.DataFrame(list(storage.orders.values()))
    if trials_df is None:
        trials_df = pd.DataFrame(list(storage.trials.values()))

    if events_df.empty:
        result_df = pd.DataFrame(columns=['user_id'] + FUNNEL_STEPS)
        if users_df is not None and not users_df.empty:
            result_df = pd.DataFrame({'user_id': users_df['user_id']})
            for step in FUNNEL_STEPS:
                result_df[step] = np.nan
        return result_df

    visit_df = events_df.copy()
    visit_df['uid'] = visit_df['user_id'].where(
        visit_df['user_id'].notna(),
        'anonymous_' + visit_df['device_id'].astype(str).str[:8]
    )
    visit_times = visit_df.groupby('uid')['event_time'].min()

    all_uids = set(visit_times.index.tolist())
    if not users_df.empty:
        all_uids.update(users_df['user_id'].tolist())

    funnel_data = {'user_id': list(all_uids)}
    for step in FUNNEL_STEPS:
        funnel_data[step] = [np.nan] * len(all_uids)

    df = pd.DataFrame(funnel_data)
    df = df.set_index('user_id')

    df['visit'] = visit_times

    if not users_df.empty:
        users_idx = users_df.set_index('user_id')
        df['register'] = users_idx['register_time']

        activate_events = events_df[events_df['event_name'] == ACTIVATION_EVENT]
        if not activate_events.empty:
            activate_times = activate_events.groupby('user_id')['event_time'].min()
            df['activate'] = activate_times

    if not trials_df.empty:
        trial_times = trials_df.groupby('user_id')['start_time'].min()
        df['trial'] = trial_times

    if not orders_df.empty:
        pay_orders = orders_df[~orders_df['is_renewal']]
        if not pay_orders.empty:
            pay_times = pay_orders.groupby('user_id')['pay_time'].min()
            df['pay'] = pay_times

        renew_orders = orders_df[orders_df['is_renewal']]
        if not renew_orders.empty:
            renew_times = renew_orders.groupby('user_id')['pay_time'].min()
            df['renew'] = renew_times

    referrals = list(storage.referrals.values())
    if referrals:
        ref_df = pd.DataFrame(referrals)
        if not ref_df.empty:
            ref_times = ref_df.groupby('referrer_id')['create_time'].min()
            df['refer'] = ref_times

    df = df.reset_index()
    df.rename(columns={'index': 'user_id'}, inplace=True)
    if 'user_id' not in df.columns:
        df['user_id'] = df.index

    if users_df is None and events_df is None and orders_df is None and trials_df is None:
        _funnel_cache = df.copy()
        _cache_key = _get_cache_key()

    return df


def calculate_funnel(users_df=None, events_df=None, orders_df=None, trials_df=None):
    funnel_df = _build_user_funnel_df(users_df, events_df, orders_df, trials_df)

    if funnel_df.empty:
        return {
            'funnel': [],
            'total_users': 0,
            'skip_paths': [],
            'step_intervals': [],
        }

    result = []
    prev_count = len(funnel_df)

    for i, step in enumerate(FUNNEL_STEPS):
        if step not in funnel_df.columns:
            count = 0
        else:
            count = int(funnel_df[step].notna().sum())

        conversion_rate = count / prev_count if prev_count > 0 else 0
        overall_rate = count / len(funnel_df) if len(funnel_df) > 0 else 0
        dropoff = prev_count - count
        dropoff_rate = dropoff / prev_count if prev_count > 0 else 0

        result.append({
            'step': step,
            'step_name': FUNNEL_STEP_NAMES.get(step, step),
            'count': count,
            'conversion_rate': round(conversion_rate, 4),
            'overall_rate': round(overall_rate, 4),
            'dropoff_count': int(dropoff),
            'dropoff_rate': round(dropoff_rate, 4),
        })
        prev_count = count

    skip_paths = _detect_skip_paths(funnel_df)
    intervals = _calculate_step_intervals(funnel_df)

    return {
        'funnel': result,
        'total_users': len(funnel_df),
        'skip_paths': skip_paths,
        'step_intervals': intervals,
    }


def _detect_skip_paths(funnel_df):
    skip_paths = []

    for i in range(len(FUNNEL_STEPS)):
        for j in range(i + 2, len(FUNNEL_STEPS)):
            from_step = FUNNEL_STEPS[i]
            to_step = FUNNEL_STEPS[j]

            if from_step not in funnel_df.columns or to_step not in funnel_df.columns:
                continue

            has_to = funnel_df[to_step].notna()
            has_from = funnel_df[from_step].notna()

            middle_steps = FUNNEL_STEPS[i + 1:j]
            has_no_middle = pd.Series(True, index=funnel_df.index)
            for ms in middle_steps:
                if ms in funnel_df.columns:
                    has_no_middle = has_no_middle & funnel_df[ms].isna()

            skip_count = int((has_to & has_from & has_no_middle).sum())

            if skip_count > 0:
                to_count = int(funnel_df[to_step].notna().sum())
                skip_paths.append({
                    'from_step': from_step,
                    'from_step_name': FUNNEL_STEP_NAMES.get(from_step, from_step),
                    'to_step': to_step,
                    'to_step_name': FUNNEL_STEP_NAMES.get(to_step, to_step),
                    'skip_count': skip_count,
                    'skip_ratio': round(skip_count / to_count if to_count > 0 else 0, 4),
                    'skipped_steps': middle_steps,
                })

    return skip_paths


def _calculate_step_intervals(funnel_df):
    intervals = []

    for i in range(len(FUNNEL_STEPS) - 1):
        from_step = FUNNEL_STEPS[i]
        to_step = FUNNEL_STEPS[i + 1]

        if from_step not in funnel_df.columns or to_step not in funnel_df.columns:
            continue

        both_mask = funnel_df[from_step].notna() & funnel_df[to_step].notna()
        both_count = int(both_mask.sum())
        if both_count == 0:
            intervals.append({
                'from_step': from_step,
                'from_step_name': FUNNEL_STEP_NAMES.get(from_step, from_step),
                'to_step': to_step,
                'to_step_name': FUNNEL_STEP_NAMES.get(to_step, to_step),
                'count': 0,
                'mean_hours': 0,
                'median_hours': 0,
                'p90_hours': 0,
            })
            continue

        deltas = (funnel_df.loc[both_mask, to_step] - funnel_df.loc[both_mask, from_step]) / 3600
        deltas = deltas[deltas >= 0]

        if len(deltas) == 0:
            continue

        intervals.append({
            'from_step': from_step,
            'from_step_name': FUNNEL_STEP_NAMES.get(from_step, from_step),
            'to_step': to_step,
            'to_step_name': FUNNEL_STEP_NAMES.get(to_step, to_step),
            'count': int(len(deltas)),
            'mean_hours': round(float(deltas.mean()), 2),
            'median_hours': round(float(deltas.median()), 2),
            'p90_hours': round(float(np.percentile(deltas, 90)), 2),
            'distribution': _build_histogram(deltas.tolist()),
        })

    return intervals


def _build_histogram(values, bins=10):
    if not values:
        return {'bins': [], 'counts': []}
    arr = np.array(values)
    arr = arr[arr >= 0]
    if len(arr) == 0:
        return {'bins': [], 'counts': []}
    counts, bin_edges = np.histogram(arr, bins=bins)
    return {
        'bins': [round(float(b), 2) for b in bin_edges[1:]],
        'counts': [int(c) for c in counts],
    }


def get_funnel_version():
    from app.config import FUNNEL_VERSION
    return FUNNEL_VERSION


def get_legacy_funnel(version):
    return storage.funnel_legacy.get(version, None)
