import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict
import math

from app.config import (
    ATTRIBUTION_WINDOW_DAYS, CHANNELS,
    DEVICE_MERGE_WINDOW_DAYS
)
from app import storage

_conversion_cache = None
_cache_key = None


def _get_paying_users():
    orders = list(storage.orders.values())
    paying_users = {}
    for o in orders:
        uid = o['user_id']
        if uid not in paying_users or o['pay_time'] < paying_users[uid]['pay_time']:
            paying_users[uid] = o
    return paying_users


def _build_conversions():
    global _conversion_cache, _cache_key

    cache_key = (len(storage.orders), len(storage.events), len(storage.users))
    if _conversion_cache is not None and _cache_key == cache_key:
        return _conversion_cache

    paying_users = _get_paying_users()
    event_streams = storage.user_event_streams

    if not event_streams:
        storage.build_event_streams()
        event_streams = storage.user_event_streams

    conversions = []

    for uid, order in paying_users.items():
        pay_time = order['pay_time']
        cutoff = pay_time - ATTRIBUTION_WINDOW_DAYS * 86400

        user_events = event_streams.get(uid, [])

        user = storage.users.get(uid)
        device_id = user.get('device_id') if user else None
        if device_id:
            anon_id = 'anonymous_' + device_id[:8]
            if anon_id in event_streams and anon_id != uid:
                user_events = user_events + event_streams.get(anon_id, [])

        touchpoints = []
        for evt in user_events:
            evt_time = evt['event_time']
            if cutoff <= evt_time <= pay_time:
                touchpoints.append({
                    'channel': evt.get('channel', '未知'),
                    'event_time': evt_time,
                    'event_name': evt.get('event_name', ''),
                })

        touchpoints.sort(key=lambda x: x['event_time'])
        conversions.append({
            'user_id': uid,
            'pay_time': pay_time,
            'amount': order['amount'],
            'touchpoints': touchpoints,
        })

    _conversion_cache = conversions
    _cache_key = cache_key
    return conversions


def first_touch_attribution():
    conversions = _build_conversions()
    channel_revenue = defaultdict(float)
    channel_count = defaultdict(int)

    for conv in conversions:
        touchpoints = conv['touchpoints']
        if not touchpoints:
            channel = 'direct/none'
        else:
            channel = touchpoints[0]['channel']

        channel_revenue[channel] += conv['amount']
        channel_count[channel] += 1

    result = []
    total = sum(channel_count.values())
    for ch in CHANNELS + ['direct/none']:
        count = channel_count.get(ch, 0)
        rev = channel_revenue.get(ch, 0)
        result.append({
            'channel': ch,
            'conversions': count,
            'revenue': round(rev, 2),
            'share': round(count / total if total > 0 else 0, 4),
        })

    result.sort(key=lambda x: x['conversions'], reverse=True)
    return result


def last_touch_attribution():
    conversions = _build_conversions()
    channel_revenue = defaultdict(float)
    channel_count = defaultdict(int)

    for conv in conversions:
        touchpoints = conv['touchpoints']
        if not touchpoints:
            channel = 'direct/none'
        else:
            channel = touchpoints[-1]['channel']

        channel_revenue[channel] += conv['amount']
        channel_count[channel] += 1

    result = []
    total = sum(channel_count.values())
    for ch in CHANNELS + ['direct/none']:
        count = channel_count.get(ch, 0)
        rev = channel_revenue.get(ch, 0)
        result.append({
            'channel': ch,
            'conversions': count,
            'revenue': round(rev, 2),
            'share': round(count / total if total > 0 else 0, 4),
        })

    result.sort(key=lambda x: x['conversions'], reverse=True)
    return result


def linear_attribution():
    conversions = _build_conversions()
    channel_revenue = defaultdict(float)
    channel_count = defaultdict(float)

    for conv in conversions:
        touchpoints = conv['touchpoints']
        if not touchpoints:
            channel_count['direct/none'] += 1
            channel_revenue['direct/none'] += conv['amount']
        else:
            unique_channels = list(dict.fromkeys([tp['channel'] for tp in touchpoints]))
            n = len(unique_channels)
            weight_per = 1.0 / n
            rev_per = conv['amount'] / n
            for ch in unique_channels:
                channel_count[ch] += weight_per
                channel_revenue[ch] += rev_per

    result = []
    total = sum(channel_count.values())
    for ch in CHANNELS + ['direct/none']:
        count = channel_count.get(ch, 0)
        rev = channel_revenue.get(ch, 0)
        result.append({
            'channel': ch,
            'conversions': round(count, 2),
            'revenue': round(rev, 2),
            'share': round(count / total if total > 0 else 0, 4),
        })

    result.sort(key=lambda x: x['conversions'], reverse=True)
    return result


def time_decay_attribution(half_life_days=7):
    conversions = _build_conversions()
    channel_revenue = defaultdict(float)
    channel_count = defaultdict(float)
    half_life_sec = half_life_days * 86400

    for conv in conversions:
        touchpoints = conv['touchpoints']
        pay_time = conv['pay_time']
        if not touchpoints:
            channel_count['direct/none'] += 1
            channel_revenue['direct/none'] += conv['amount']
        else:
            weights = []
            for tp in touchpoints:
                delta = pay_time - tp['event_time']
                weight = math.pow(0.5, delta / half_life_sec) if delta > 0 else 1.0
                weights.append(weight)

            total_weight = sum(weights)
            if total_weight > 0:
                normalized = [w / total_weight for w in weights]
                for i, tp in enumerate(touchpoints):
                    ch = tp['channel']
                    channel_count[ch] += normalized[i]
                    channel_revenue[ch] += conv['amount'] * normalized[i]

    result = []
    total = sum(channel_count.values())
    for ch in CHANNELS + ['direct/none']:
        count = channel_count.get(ch, 0)
        rev = channel_revenue.get(ch, 0)
        result.append({
            'channel': ch,
            'conversions': round(count, 2),
            'revenue': round(rev, 2),
            'share': round(count / total if total > 0 else 0, 4),
        })

    result.sort(key=lambda x: x['conversions'], reverse=True)
    return result


def u_shaped_attribution():
    conversions = _build_conversions()
    channel_revenue = defaultdict(float)
    channel_count = defaultdict(float)

    for conv in conversions:
        touchpoints = conv['touchpoints']
        if not touchpoints:
            channel_count['direct/none'] += 1
            channel_revenue['direct/none'] += conv['amount']
        elif len(touchpoints) == 1:
            ch = touchpoints[0]['channel']
            channel_count[ch] += 1
            channel_revenue[ch] += conv['amount']
        else:
            first_weight = 0.4
            last_weight = 0.4
            middle_weight = 0.2

            first_ch = touchpoints[0]['channel']
            last_ch = touchpoints[-1]['channel']

            middle_tps = touchpoints[1:-1]
            unique_middle = list(dict.fromkeys(
                [tp['channel'] for tp in middle_tps
                 if tp['channel'] != first_ch and tp['channel'] != last_ch]
            ))
            n_middle = len(unique_middle)

            if n_middle == 0:
                first_weight = 0.5
                last_weight = 0.5
            else:
                weight_per_middle = middle_weight / n_middle
                for ch in unique_middle:
                    channel_count[ch] += weight_per_middle
                    channel_revenue[ch] += conv['amount'] * weight_per_middle

            if first_ch == last_ch:
                channel_count[first_ch] += first_weight + last_weight
                channel_revenue[first_ch] += conv['amount'] * (first_weight + last_weight)
            else:
                channel_count[first_ch] += first_weight
                channel_revenue[first_ch] += conv['amount'] * first_weight
                channel_count[last_ch] += last_weight
                channel_revenue[last_ch] += conv['amount'] * last_weight

    result = []
    total = sum(channel_count.values())
    for ch in CHANNELS + ['direct/none']:
        count = channel_count.get(ch, 0)
        rev = channel_revenue.get(ch, 0)
        result.append({
            'channel': ch,
            'conversions': round(count, 2),
            'revenue': round(rev, 2),
            'share': round(count / total if total > 0 else 0, 4),
        })

    result.sort(key=lambda x: x['conversions'], reverse=True)
    return result


def all_attribution_models():
    return {
        'first_touch': first_touch_attribution(),
        'last_touch': last_touch_attribution(),
        'linear': linear_attribution(),
        'time_decay': time_decay_attribution(),
        'u_shaped': u_shaped_attribution(),
    }
