import random
import string
import uuid
from datetime import datetime, timedelta
from collections import defaultdict

from app.config import (
    SEED_USERS, SEED_ORDERS, SEED_EVENTS,
    CHANNELS, DEVICES, CITIES, TRIAL_DAYS,
    ACTIVATION_EVENT
)
from app import storage


def _gen_id(prefix=''):
    return prefix + uuid.uuid4().hex[:12]


def _random_date(days_back=90):
    now = datetime.now()
    delta = timedelta(days=random.randint(0, days_back),
                      hours=random.randint(0, 23),
                      minutes=random.randint(0, 59),
                      seconds=random.randint(0, 59))
    return (now - delta).timestamp()


def _random_device_id():
    return ''.join(random.choices(string.hexdigits.lower(), k=16))


def seed_all():
    print(f"Seeding data: {SEED_USERS} users, {SEED_ORDERS} orders, {SEED_EVENTS} events...")
    random.seed(42)
    _seed_users()
    _seed_events()
    _seed_orders()
    _seed_trials()
    _seed_referrals()
    storage.build_event_streams()
    print("Seed complete.")


def _seed_users():
    user_type_probs = [0.4, 0.25, 0.15, 0.1, 0.1]
    age_weights = list(range(18, 55))

    for i in range(SEED_USERS):
        user_id = _gen_id('u_')
        device_id = _random_device_id()
        channel = random.choices(CHANNELS, weights=[0.3, 0.25, 0.2, 0.15, 0.1])[0]
        device = random.choices(DEVICES, weights=[0.3, 0.35, 0.2, 0.1, 0.05])[0]
        user_type = random.choices(
            ['新用户', '老用户', '付费用户', '会员用户', '企业用户'],
            weights=user_type_probs
        )[0]
        city = random.choice(CITIES)
        age = random.choice(age_weights)
        register_time = _random_date(90)

        user = {
            'user_id': user_id,
            'device_id': device_id,
            'channel': channel,
            'device': device,
            'user_type': user_type,
            'city': city,
            'age': age,
            'register_time': register_time,
            'is_activated': False,
            'is_trial': False,
            'is_paid': False,
            'is_renewed': False,
            'referred_by': None,
            'referral_count': 0,
        }
        storage.add_user(user_id, user)
        storage.device_user_map[device_id] = user_id

    for i in range(200):
        device_id = _random_device_id()
        anon_id = 'anonymous_' + device_id[:8]
        storage.anonymous_ids.add(anon_id)
        storage.device_user_map[device_id] = anon_id


def _seed_events():
    event_types = [
        ('page_view', 0.35),
        ('click', 0.2),
        ('scroll', 0.1),
        ('search', 0.08),
        ('download', 0.05),
        (ACTIVATION_EVENT, 0.07),
        ('login', 0.05),
        ('view_price', 0.04),
        ('start_trial', 0.03),
        ('purchase_click', 0.03),
    ]

    pages = ['/home', '/products', '/pricing', '/dashboard', '/projects', '/settings', '/docs', '/about']

    user_ids = list(storage.users.keys())
    anon_devices = list(storage.anonymous_ids)

    events_per_user = SEED_EVENTS // (len(user_ids) + len(anon_devices))

    event_count = 0
    for uid in user_ids:
        user = storage.users[uid]
        n_events = max(1, int(random.gauss(events_per_user, events_per_user * 0.5)))
        base_time = user['register_time']
        for j in range(n_events):
            if event_count >= SEED_EVENTS:
                break
            evt_type = random.choices([e[0] for e in event_types], weights=[e[1] for e in event_types])[0]
            evt_time = base_time + random.randint(0, int(timedelta(days=60).total_seconds()))
            duration = random.randint(100, 300000) if evt_type in ['page_view', 'scroll'] else random.randint(1000, 10000)

            evt = {
                'event_id': _gen_id('e_'),
                'user_id': uid,
                'device_id': user['device_id'],
                'event_name': evt_type,
                'event_time': evt_time,
                'page': random.choice(pages),
                'duration_ms': duration,
                'channel': user['channel'],
                'device': user['device'],
            }
            storage.add_event(evt)
            event_count += 1

            if evt_type == ACTIVATION_EVENT:
                user['is_activated'] = True

    for anon_id in anon_devices:
        if event_count >= SEED_EVENTS:
            break
        n_events = max(1, int(random.gauss(5, 3)))
        device_id = anon_id.replace('anonymous_', '') + ''.join(random.choices(string.hexdigits.lower(), k=8))
        base_time = _random_date(30)
        for j in range(n_events):
            if event_count >= SEED_EVENTS:
                break
            evt_type = random.choice(['page_view', 'click', 'scroll', 'search'])
            evt_time = base_time + random.randint(0, 86400)
            evt = {
                'event_id': _gen_id('e_'),
                'user_id': None,
                'device_id': device_id,
                'event_name': evt_type,
                'event_time': evt_time,
                'page': random.choice(pages),
                'duration_ms': random.randint(100, 50000),
                'channel': random.choice(CHANNELS),
                'device': random.choice(DEVICES),
            }
            storage.add_event(evt)
            event_count += 1

    while event_count < SEED_EVENTS:
        uid = random.choice(user_ids)
        user = storage.users[uid]
        evt_type = random.choices([e[0] for e in event_types], weights=[e[1] for e in event_types])[0]
        evt_time = user['register_time'] + random.randint(0, int(timedelta(days=90).total_seconds()))
        evt = {
            'event_id': _gen_id('e_'),
            'user_id': uid,
            'device_id': user['device_id'],
            'event_name': evt_type,
            'event_time': evt_time,
            'page': random.choice(pages),
            'duration_ms': random.randint(100, 300000),
            'channel': user['channel'],
            'device': user['device'],
        }
        storage.add_event(evt)
        event_count += 1


def _seed_orders():
    paid_users = [u for u in storage.users.values() if u['user_type'] in ['付费用户', '会员用户', '企业用户']]
    random.shuffle(paid_users)

    order_count = 0
    for user in paid_users:
        if order_count >= SEED_ORDERS:
            break
        if not user['is_activated']:
            continue

        is_renewal = random.random() < 0.3
        auto_renew = is_renewal and random.random() < 0.6

        amount = random.choice([99, 199, 299, 499, 999])
        if is_renewal:
            amount = int(amount * random.uniform(0.8, 1.0))

        pay_time = user['register_time'] + random.randint(86400, int(timedelta(days=30).total_seconds()))

        order = {
            'order_id': _gen_id('o_'),
            'user_id': user['user_id'],
            'amount': amount,
            'pay_time': pay_time,
            'is_renewal': is_renewal,
            'auto_renew': auto_renew,
            'status': 'success',
            'plan': random.choice(['basic', 'pro', 'enterprise']),
        }
        storage.add_order(order['order_id'], order)
        user['is_paid'] = True
        if is_renewal:
            user['is_renewed'] = True
        order_count += 1


def _seed_trials():
    trial_users = [u for u in storage.users.values() if u['is_activated'] and not u['is_paid']]
    random.shuffle(trial_users)

    n_trials = min(600, len(trial_users))
    for i in range(n_trials):
        user = trial_users[i]
        start_time = user['register_time'] + random.randint(3600, int(timedelta(days=7).total_seconds()))
        end_time = start_time + TRIAL_DAYS * 86400
        now = datetime.now().timestamp()

        status = 'active' if end_time > now else 'expired'
        if status == 'expired' and random.random() < 0.15:
            status = 'converted'

        trial = {
            'trial_id': _gen_id('t_'),
            'user_id': user['user_id'],
            'start_time': start_time,
            'end_time': end_time,
            'status': status,
            'plan': 'pro_trial',
        }
        storage.add_trial(trial['trial_id'], trial)
        user['is_trial'] = True


def _seed_referrals():
    paid_users = [u for u in storage.users.values() if u['is_paid']]
    all_users = list(storage.users.values())
    random.shuffle(all_users)

    referrers = random.sample(paid_users, min(100, len(paid_users)))

    referral_count = 0
    for referrer in referrers:
        n_refs = random.randint(1, 5)
        for _ in range(n_refs):
            if referral_count >= 150:
                break
            referee = random.choice(all_users)
            if referee['user_id'] == referrer['user_id']:
                continue
            if referee['referred_by']:
                continue
            if not referee['is_paid']:
                continue

            referee['referred_by'] = referrer['user_id']
            referrer['referral_count'] += 1

            referral = {
                'referral_id': _gen_id('r_'),
                'referrer_id': referrer['user_id'],
                'referee_id': referee['user_id'],
                'reward_points': random.choice([100, 200, 500]),
                'is_first_pay': True,
                'create_time': referee['register_time'] + 86400,
            }
            storage.add_referral(referral['referral_id'], referral)
            referral_count += 1
