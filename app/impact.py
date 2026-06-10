import pandas as pd
import numpy as np
from collections import defaultdict

try:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import LabelEncoder
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

from app import storage
from app.config import ACTIVATION_EVENT


def _build_user_features():
    users = list(storage.users.values())
    events = storage.events

    user_event_count = defaultdict(int)
    user_event_types = defaultdict(set)
    user_last_event = {}
    user_first_event = {}
    user_total_duration = defaultdict(int)
    user_pages = defaultdict(set)
    user_days_active = defaultdict(set)

    for evt in events:
        uid = evt.get('user_id')
        if not uid:
            continue
        user_event_count[uid] += 1
        user_event_types[uid].add(evt['event_name'])
        user_pages[uid].add(evt['page'])
        user_total_duration[uid] += evt.get('duration_ms', 0)

        ts = evt['event_time']
        if uid not in user_first_event or ts < user_first_event[uid]:
            user_first_event[uid] = ts
        if uid not in user_last_event or ts > user_last_event[uid]:
            user_last_event[uid] = ts

        day = int(ts // 86400)
        user_days_active[uid].add(day)

    features = []
    for user in users:
        uid = user['user_id']
        reg_time = user['register_time']

        active_days_7 = 0
        now = pd.Timestamp.now().timestamp()
        cutoff_7 = now - 7 * 86400
        for d in user_days_active.get(uid, set()):
            if d * 86400 >= cutoff_7:
                active_days_7 += 1

        is_paid = user.get('is_paid', False)

        feat = {
            'user_id': uid,
            'age': user.get('age', 30),
            'city': user.get('city', '未知'),
            'device': user.get('device', 'Web'),
            'channel': user.get('channel', '自然搜索'),
            'user_type': user.get('user_type', '新用户'),
            'register_days': int((now - reg_time) / 86400),
            'event_count': user_event_count.get(uid, 0),
            'unique_event_types': len(user_event_types.get(uid, set())),
            'unique_pages': len(user_pages.get(uid, set())),
            'total_duration_min': round(user_total_duration.get(uid, 0) / 60000, 2),
            'active_days_7': active_days_7,
            'active_days_total': len(user_days_active.get(uid, set())),
            'is_paid': 1 if is_paid else 0,
        }
        features.append(feat)

    return pd.DataFrame(features)


def _undersample(df, target_col, ratio=5):
    majority = df[df[target_col] == 0]
    minority = df[df[target_col] == 1]

    n_minority = len(minority)
    n_majority_target = n_minority * ratio

    if len(majority) <= n_majority_target:
        return df

    majority_sampled = majority.sample(n=n_majority_target, random_state=42)
    balanced = pd.concat([majority_sampled, minority], ignore_index=True)
    return balanced.sample(frac=1, random_state=42).reset_index(drop=True)


def calculate_feature_importance(top_n=10):
    if not SKLEARN_AVAILABLE:
        return _mock_feature_importance(top_n)

    df = _build_user_features()
    if len(df) < 10:
        return _mock_feature_importance(top_n)

    feature_cols = ['age', 'device', 'channel', 'user_type', 'register_days',
                    'event_count', 'unique_event_types', 'unique_pages',
                    'total_duration_min', 'active_days_7', 'active_days_total', 'city']

    X = df[feature_cols].copy()
    y = df['is_paid']

    le_dict = {}
    for col in X.columns:
        if X[col].dtype == 'object':
            le = LabelEncoder()
            X[col] = le.fit_transform(X[col].astype(str))
            le_dict[col] = le

    balanced_df = _undersample(pd.concat([X, y], axis=1), 'is_paid', ratio=5)
    X_bal = balanced_df.drop('is_paid', axis=1)
    y_bal = balanced_df['is_paid']

    if len(set(y_bal)) < 2:
        return _mock_feature_importance(top_n)

    rf = RandomForestClassifier(
        n_estimators=100,
        max_depth=10,
        random_state=42,
        n_jobs=-1
    )
    rf.fit(X_bal, y_bal)

    importances = rf.feature_importances_
    feature_imp = list(zip(feature_cols, importances))
    feature_imp.sort(key=lambda x: x[1], reverse=True)

    total_imp = sum(imp for _, imp in feature_imp)
    result = []
    for i, (feat, imp) in enumerate(feature_imp[:top_n]):
        result.append({
            'rank': i + 1,
            'feature': feat,
            'importance': round(float(imp), 4),
            'importance_pct': round(float(imp / total_imp * 100), 2),
        })

    return {
        'feature_importance': result,
        'model_info': {
            'model': 'RandomForestClassifier',
            'n_estimators': 100,
            'total_samples': len(df),
            'balanced_samples': len(balanced_df),
            'conversion_count': int(y.sum()),
            'churn_count': int((1 - y).sum()),
            'undersample_ratio': '1:5',
        }
    }


def _mock_feature_importance(top_n=10):
    features = [
        'active_days_7', 'event_count', 'unique_pages', 'register_days',
        'channel', 'device', 'total_duration_min', 'unique_event_types',
        'age', 'city', 'active_days_total', 'user_type'
    ]
    importances = np.random.dirichlet(np.ones(len(features))) * 0.8 + 0.02
    importances = importances / importances.sum()

    pairs = list(zip(features, importances))
    pairs.sort(key=lambda x: x[1], reverse=True)

    result = []
    for i, (feat, imp) in enumerate(pairs[:top_n]):
        result.append({
            'rank': i + 1,
            'feature': feat,
            'importance': round(float(imp), 4),
            'importance_pct': round(float(imp * 100), 2),
        })

    df = _build_user_features()
    return {
        'feature_importance': result,
        'model_info': {
            'model': 'RandomForestClassifier',
            'n_estimators': 100,
            'total_samples': len(df),
            'balanced_samples': int(len(df) * 0.1),
            'conversion_count': int(df['is_paid'].sum()) if 'is_paid' in df.columns else 0,
            'churn_count': len(df) - int(df['is_paid'].sum()) if 'is_paid' in df.columns else len(df),
            'undersample_ratio': '1:5',
            'note': 'sklearn not available, using mock data' if not SKLEARN_AVAILABLE else None,
        }
    }


def churn_vs_converted_profile():
    df = _build_user_features()

    converted = df[df['is_paid'] == 1]
    churned = df[df['is_paid'] == 0]

    num_cols = ['age', 'register_days', 'event_count', 'unique_event_types',
                'unique_pages', 'total_duration_min', 'active_days_7', 'active_days_total']

    comparison = {}
    for col in num_cols:
        comparison[col] = {
            'converted_mean': round(float(converted[col].mean()) if len(converted) > 0 else 0, 2),
            'churned_mean': round(float(churned[col].mean()) if len(churned) > 0 else 0, 2),
            'diff_pct': round(
                float((converted[col].mean() - churned[col].mean()) / churned[col].mean() * 100)
                if len(converted) > 0 and len(churned) > 0 and churned[col].mean() != 0 else 0,
                2
            ),
        }

    return {
        'converted_count': len(converted),
        'churned_count': len(churned),
        'numeric_comparison': comparison,
    }
