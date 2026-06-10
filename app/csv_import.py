import pandas as pd
import io
from datetime import datetime

from app import storage

COLUMN_MAPPINGS = {
    'user_id': ['user_id', '用户ID', '用户id', '用户编号'],
    'name': ['name', '姓名', '用户名', '用户姓名'],
    'email': ['email', '邮箱', '电子邮件'],
    'device_id': ['device_id', '设备ID', '设备id', '设备编号'],
    'channel': ['channel', '渠道', '来源渠道', '来源'],
    'device': ['device', '设备', '设备类型'],
    'user_type': ['user_type', '用户类型', '用户属性'],
    'city': ['city', '城市', '所在城市'],
    'age': ['age', '年龄'],
    'register_time': ['register_time', '注册时间', '注册日期'],
    'event_id': ['event_id', '事件ID', '事件id'],
    'event_name': ['event_name', '事件名', '事件名称', '事件'],
    'event_time': ['event_time', '事件时间', '发生时间'],
    'page': ['page', '页面', '页面路径'],
    'duration_ms': ['duration_ms', '时长', '停留时长', '持续时间'],
    'order_id': ['order_id', '订单ID', '订单id', '订单编号'],
    'amount': ['amount', '金额', '订单金额', '支付金额'],
    'pay_time': ['pay_time', '支付时间', '付款时间'],
    'is_renewal': ['is_renewal', '是否续费', '续费'],
    'auto_renew': ['auto_renew', '自动续费', '是否自动续费'],
}

REQUIRED_USER_COLS = ['user_id', 'register_time']
REQUIRED_EVENT_COLS = ['event_id', 'event_name', 'event_time']
REQUIRED_ORDER_COLS = ['order_id', 'user_id', 'amount', 'pay_time']


def _normalize_columns(df):
    col_map = {}
    for actual_col in df.columns:
        lower_col = actual_col.strip().lower()
        for canonical, aliases in COLUMN_MAPPINGS.items():
            for alias in aliases:
                if alias.lower() == lower_col or alias.strip() == actual_col.strip():
                    col_map[actual_col] = canonical
                    break
            if actual_col in col_map:
                break
    df = df.rename(columns=col_map)
    return df


def _validate_columns(df, required_cols, data_type):
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        return {
            'valid': False,
            'error': f'{data_type}数据缺少关键列: {", ".join(missing)}',
            'missing_columns': missing,
        }
    return {'valid': True}


def import_users_csv(file_content):
    try:
        df = pd.read_csv(io.StringIO(file_content.decode('utf-8') if isinstance(file_content, bytes) else file_content))
    except Exception as e:
        return {'success': False, 'error': f'CSV解析失败: {str(e)}'}

    df = _normalize_columns(df)
    validation = _validate_columns(df, REQUIRED_USER_COLS, '用户')
    if not validation['valid']:
        return {'success': False, 'error': validation['error'], 'missing_columns': validation.get('missing_columns', [])}

    imported = 0
    errors = []

    for idx, row in df.iterrows():
        try:
            user_id = str(row['user_id'])
            reg_time = row['register_time']
            if isinstance(reg_time, str):
                reg_time = pd.to_datetime(reg_time).timestamp()
            elif isinstance(reg_time, (int, float)):
                reg_time = float(reg_time)

            user_data = {
                'user_id': user_id,
                'device_id': str(row.get('device_id', '')),
                'channel': str(row.get('channel', '自然搜索')),
                'device': str(row.get('device', 'Web')),
                'user_type': str(row.get('user_type', '新用户')),
                'city': str(row.get('city', '未知')),
                'age': int(row['age']) if 'age' in row and pd.notna(row['age']) else 30,
                'register_time': float(reg_time),
                'is_activated': False,
                'is_trial': False,
                'is_paid': False,
                'is_renewed': False,
                'referred_by': None,
                'referral_count': 0,
            }
            storage.add_user(user_id, user_data)
            imported += 1
        except Exception as e:
            errors.append(f'第{idx+2}行: {str(e)}')

    storage.build_event_streams()

    return {
        'success': True,
        'imported': imported,
        'errors': errors,
        'total_rows': len(df),
    }


def import_events_csv(file_content):
    try:
        df = pd.read_csv(io.StringIO(file_content.decode('utf-8') if isinstance(file_content, bytes) else file_content))
    except Exception as e:
        return {'success': False, 'error': f'CSV解析失败: {str(e)}'}

    df = _normalize_columns(df)
    validation = _validate_columns(df, REQUIRED_EVENT_COLS, '事件')
    if not validation['valid']:
        return {'success': False, 'error': validation['error'], 'missing_columns': validation.get('missing_columns', [])}

    imported = 0
    errors = []

    for idx, row in df.iterrows():
        try:
            evt_time = row['event_time']
            if isinstance(evt_time, str):
                evt_time = pd.to_datetime(evt_time).timestamp()
            elif isinstance(evt_time, (int, float)):
                evt_time = float(evt_time)

            evt = {
                'event_id': str(row['event_id']),
                'user_id': str(row['user_id']) if 'user_id' in row and pd.notna(row['user_id']) else None,
                'device_id': str(row['device_id']) if 'device_id' in row and pd.notna(row['device_id']) else None,
                'event_name': str(row['event_name']),
                'event_time': float(evt_time),
                'page': str(row.get('page', '/')),
                'duration_ms': int(row['duration_ms']) if 'duration_ms' in row and pd.notna(row['duration_ms']) else 0,
                'channel': str(row.get('channel', '未知')),
                'device': str(row.get('device', 'Web')),
            }
            storage.add_event(evt)
            imported += 1
        except Exception as e:
            errors.append(f'第{idx+2}行: {str(e)}')

    storage.build_event_streams()

    return {
        'success': True,
        'imported': imported,
        'errors': errors,
        'total_rows': len(df),
    }


def import_orders_csv(file_content):
    try:
        df = pd.read_csv(io.StringIO(file_content.decode('utf-8') if isinstance(file_content, bytes) else file_content))
    except Exception as e:
        return {'success': False, 'error': f'CSV解析失败: {str(e)}'}

    df = _normalize_columns(df)
    validation = _validate_columns(df, REQUIRED_ORDER_COLS, '订单')
    if not validation['valid']:
        return {'success': False, 'error': validation['error'], 'missing_columns': validation.get('missing_columns', [])}

    imported = 0
    errors = []

    for idx, row in df.iterrows():
        try:
            pay_time = row['pay_time']
            if isinstance(pay_time, str):
                pay_time = pd.to_datetime(pay_time).timestamp()
            elif isinstance(pay_time, (int, float)):
                pay_time = float(pay_time)

            is_renewal = False
            if 'is_renewal' in row:
                val = row['is_renewal']
                if isinstance(val, bool):
                    is_renewal = val
                elif isinstance(val, str):
                    is_renewal = val.lower() in ['true', '1', '是', 'yes']
                else:
                    is_renewal = bool(val)

            auto_renew = False
            if 'auto_renew' in row:
                val = row['auto_renew']
                if isinstance(val, bool):
                    auto_renew = val
                elif isinstance(val, str):
                    auto_renew = val.lower() in ['true', '1', '是', 'yes']
                else:
                    auto_renew = bool(val)

            order = {
                'order_id': str(row['order_id']),
                'user_id': str(row['user_id']),
                'amount': float(row['amount']),
                'pay_time': float(pay_time),
                'is_renewal': is_renewal,
                'auto_renew': auto_renew,
                'status': 'success',
                'plan': str(row.get('plan', 'pro')),
            }
            storage.add_order(order['order_id'], order)
            imported += 1
        except Exception as e:
            errors.append(f'第{idx+2}行: {str(e)}')

    return {
        'success': True,
        'imported': imported,
        'errors': errors,
        'total_rows': len(df),
    }


def get_supported_columns():
    return {
        'user_columns': list(COLUMN_MAPPINGS.keys()),
        'event_columns': list(COLUMN_MAPPINGS.keys()),
        'order_columns': list(COLUMN_MAPPINGS.keys()),
        'column_aliases': COLUMN_MAPPINGS,
    }
