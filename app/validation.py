from functools import wraps
from flask import request, jsonify

from app.config import FUNNEL_STEPS, TIME_WINDOWS


VALID_DIMENSIONS = {'channel', 'device', 'user_type', 'time_window'}
VALID_METRICS = set(FUNNEL_STEPS)
VALID_TIME_WINDOWS = set(TIME_WINDOWS)
VALID_REPORT_TYPES = {'weekly', 'monthly'}

MAX_WEEKS = 52
MIN_WEEKS = 1
MAX_TOP_N = 50
MIN_TOP_N = 1
MAX_HOURS = 24 * 30
MIN_HOURS = 1
MAX_THRESHOLD = 1.0
MIN_THRESHOLD = 0.01
MAX_COOLDOWN_HOURS = 24 * 7
MIN_COOLDOWN_HOURS = 1


class ValidationError(Exception):
    def __init__(self, message, field=None):
        self.message = message
        self.field = field
        super().__init__(message)


def validate_int(value, field_name, min_val=None, max_val=None, default=None):
    if value is None or value == '':
        if default is not None:
            return default
        raise ValidationError(f'{field_name} is required', field_name)

    try:
        num = int(value)
    except (ValueError, TypeError):
        raise ValidationError(
            f'{field_name} must be a valid integer, got: {value}',
            field_name
        )

    if min_val is not None and num < min_val:
        raise ValidationError(
            f'{field_name} must be >= {min_val}, got: {num}',
            field_name
        )
    if max_val is not None and num > max_val:
        raise ValidationError(
            f'{field_name} must be <= {max_val}, got: {num}',
            field_name
        )

    return num


def validate_float(value, field_name, min_val=None, max_val=None, default=None):
    if value is None or value == '':
        if default is not None:
            return default
        raise ValidationError(f'{field_name} is required', field_name)

    try:
        num = float(value)
    except (ValueError, TypeError):
        raise ValidationError(
            f'{field_name} must be a valid number, got: {value}',
            field_name
        )

    if min_val is not None and num < min_val:
        raise ValidationError(
            f'{field_name} must be >= {min_val}, got: {num}',
            field_name
        )
    if max_val is not None and num > max_val:
        raise ValidationError(
            f'{field_name} must be <= {max_val}, got: {num}',
            field_name
        )

    return num


def validate_enum(value, field_name, valid_values, default=None):
    if value is None or value == '':
        if default is not None:
            return default
        raise ValidationError(f'{field_name} is required', field_name)

    if value not in valid_values:
        valid_str = ', '.join(sorted(valid_values))
        raise ValidationError(
            f'{field_name} must be one of [{valid_str}], got: {value}',
            field_name
        )

    return value


def validate_str(value, field_name, min_len=0, max_len=256, default=None):
    if value is None or value == '':
        if default is not None:
            return default
        raise ValidationError(f'{field_name} is required', field_name)

    if not isinstance(value, str):
        raise ValidationError(
            f'{field_name} must be a string, got: {type(value).__name__}',
            field_name
        )

    if len(value) < min_len:
        raise ValidationError(
            f'{field_name} must be at least {min_len} characters',
            field_name
        )
    if len(value) > max_len:
        raise ValidationError(
            f'{field_name} must be at most {max_len} characters',
            field_name
        )

    return value


def error_response(error, status_code=400):
    if isinstance(error, ValidationError):
        return jsonify({
            'error': error.message,
            'field': error.field,
            'code': 'validation_error'
        }), status_code
    return jsonify({'error': str(error), 'code': 'error'}), status_code


def get_query_int(name, min_val=None, max_val=None, default=None):
    value = request.args.get(name)
    return validate_int(value, name, min_val=min_val, max_val=max_val, default=default)


def get_query_str(name, min_len=0, max_len=256, default=None):
    value = request.args.get(name)
    return validate_str(value, name, min_len=min_len, max_len=max_len, default=default)


def get_query_enum(name, valid_values, default=None):
    value = request.args.get(name)
    return validate_enum(value, name, valid_values, default=default)


def get_json_int(data, name, min_val=None, max_val=None, default=None):
    value = data.get(name) if data else None
    return validate_int(value, name, min_val=min_val, max_val=max_val, default=default)


def get_json_float(data, name, min_val=None, max_val=None, default=None):
    value = data.get(name) if data else None
    return validate_float(value, name, min_val=min_val, max_val=max_val, default=default)


def get_json_str(data, name, min_len=0, max_len=256, default=None):
    value = data.get(name) if data else None
    return validate_str(value, name, min_len=min_len, max_len=max_len, default=default)


def get_json_enum(data, name, valid_values, default=None):
    value = data.get(name) if data else None
    return validate_enum(value, name, valid_values, default=default)
