from flask import Blueprint, jsonify, request, send_from_directory
import os

from app.config import PORT, FUNNEL_VERSION, REPORT_DIR, FUNNEL_STEPS
from app import storage
from app.funnel import calculate_funnel, get_funnel_version
from app.segment import (
    segment_all, segment_by_channel, segment_by_device,
    segment_by_user_type, segment_by_time_window, compare_dimensions
)
from app.attribution import (
    all_attribution_models, first_touch_attribution, last_touch_attribution,
    linear_attribution, time_decay_attribution, u_shaped_attribution
)
from app.cohort import cohort_analysis, cohort_summary
from app.impact import calculate_feature_importance, churn_vs_converted_profile
from app.anomaly import check_anomalies, get_alert_history, update_threshold, update_cooldown
from app.report import generate_report, get_report_task, verify_token
from app.csv_import import import_users_csv, import_events_csv, import_orders_csv, get_supported_columns
from app.scheduler import get_legacy_versions, get_legacy_funnel, run_trial_check_now
from app.validation import (
    ValidationError, error_response,
    get_query_int, get_query_enum, get_query_str,
    get_json_int, get_json_float, get_json_str, get_json_enum,
    validate_str, validate_enum,
    MAX_WEEKS, MIN_WEEKS, MAX_TOP_N, MIN_TOP_N,
    MAX_HOURS, MIN_HOURS, MAX_THRESHOLD, MIN_THRESHOLD,
    MAX_COOLDOWN_HOURS, MIN_COOLDOWN_HOURS,
    VALID_DIMENSIONS, VALID_METRICS, VALID_TIME_WINDOWS, VALID_REPORT_TYPES,
)

api = Blueprint('api', __name__)


@api.errorhandler(ValidationError)
def handle_validation_error(e):
    return error_response(e, 400)


@api.errorhandler(400)
def handle_400(e):
    return jsonify({'error': 'Bad request', 'code': 'bad_request'}), 400


@api.errorhandler(404)
def handle_404(e):
    return jsonify({'error': 'Not found', 'code': 'not_found'}), 404


@api.errorhandler(405)
def handle_405(e):
    return jsonify({'error': 'Method not allowed', 'code': 'method_not_allowed'}), 405


@api.errorhandler(500)
def handle_500(e):
    return jsonify({'error': 'Internal server error', 'code': 'internal_error'}), 500


@api.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'ok',
        'version': FUNNEL_VERSION,
        'users': len(storage.users),
        'orders': len(storage.orders),
        'events': len(storage.events),
        'trials': len(storage.trials),
        'referrals': len(storage.referrals),
    })


@api.route('/funnel', methods=['GET'])
def get_funnel():
    result = calculate_funnel()
    return jsonify(result)


@api.route('/funnel/version', methods=['GET'])
def funnel_version():
    return jsonify({
        'current_version': get_funnel_version(),
        'legacy_versions': get_legacy_versions(),
    })


@api.route('/funnel/legacy/<version>', methods=['GET'])
def legacy_funnel(version):
    try:
        validate_str(version, 'version', min_len=1, max_len=64)
    except ValidationError as e:
        return error_response(e, 400)

    data = get_legacy_funnel(version)
    if not data:
        return jsonify({'error': 'Version not found', 'code': 'not_found'}), 404
    return jsonify(data)


@api.route('/segment', methods=['GET'])
def get_segment_all():
    result = segment_all()
    return jsonify(result)


@api.route('/segment/channel', methods=['GET'])
def get_segment_channel():
    result = segment_by_channel()
    return jsonify(result)


@api.route('/segment/device', methods=['GET'])
def get_segment_device():
    result = segment_by_device()
    return jsonify(result)


@api.route('/segment/user-type', methods=['GET'])
def get_segment_user_type():
    result = segment_by_user_type()
    return jsonify(result)


@api.route('/segment/time-window/<window>', methods=['GET'])
def get_segment_time_window(window):
    try:
        validate_enum(window, 'window', VALID_TIME_WINDOWS)
    except ValidationError as e:
        return error_response(e, 400)

    result = segment_by_time_window(window)
    return jsonify(result)


@api.route('/segment/compare', methods=['GET'])
def compare_segments():
    try:
        dimension = get_query_enum('dimension', VALID_DIMENSIONS, default='channel')
        metric = get_query_enum('metric', VALID_METRICS, default='pay')
    except ValidationError as e:
        return error_response(e, 400)

    result = compare_dimensions(dimension=dimension, metric=metric)
    return jsonify(result)


@api.route('/attribution', methods=['GET'])
def get_all_attribution():
    result = all_attribution_models()
    return jsonify(result)


@api.route('/attribution/first-touch', methods=['GET'])
def get_first_touch():
    return jsonify(first_touch_attribution())


@api.route('/attribution/last-touch', methods=['GET'])
def get_last_touch():
    return jsonify(last_touch_attribution())


@api.route('/attribution/linear', methods=['GET'])
def get_linear():
    return jsonify(linear_attribution())


@api.route('/attribution/time-decay', methods=['GET'])
def get_time_decay():
    return jsonify(time_decay_attribution())


@api.route('/attribution/u-shaped', methods=['GET'])
def get_u_shaped():
    return jsonify(u_shaped_attribution())


@api.route('/cohort', methods=['GET'])
def get_cohort():
    try:
        weeks = get_query_int('weeks', min_val=MIN_WEEKS, max_val=MAX_WEEKS, default=12)
    except ValidationError as e:
        return error_response(e, 400)

    result = cohort_analysis(weeks=weeks)
    return jsonify(result)


@api.route('/cohort/summary', methods=['GET'])
def get_cohort_summary():
    return jsonify(cohort_summary())


@api.route('/impact/feature-importance', methods=['GET'])
def get_feature_importance():
    try:
        top_n = get_query_int('top_n', min_val=MIN_TOP_N, max_val=MAX_TOP_N, default=10)
    except ValidationError as e:
        return error_response(e, 400)

    result = calculate_feature_importance(top_n=top_n)
    return jsonify(result)


@api.route('/impact/profile', methods=['GET'])
def get_profile_comparison():
    return jsonify(churn_vs_converted_profile())


@api.route('/anomaly/check', methods=['GET'])
def anomaly_check():
    result = check_anomalies()
    return jsonify(result)


@api.route('/anomaly/alerts', methods=['GET'])
def anomaly_alerts():
    try:
        hours = get_query_int('hours', min_val=MIN_HOURS, max_val=MAX_HOURS, default=24)
    except ValidationError as e:
        return error_response(e, 400)

    return jsonify(get_alert_history(hours=hours))


@api.route('/anomaly/config', methods=['POST'])
def anomaly_config():
    data = request.get_json(silent=True) or {}

    try:
        has_update = False
        result = {}

        if 'threshold' in data:
            threshold = get_json_float(
                data, 'threshold',
                min_val=MIN_THRESHOLD, max_val=MAX_THRESHOLD
            )
            r = update_threshold(threshold)
            result.update(r)
            has_update = True

        if 'cooldown_hours' in data:
            cooldown = get_json_int(
                data, 'cooldown_hours',
                min_val=MIN_COOLDOWN_HOURS, max_val=MAX_COOLDOWN_HOURS
            )
            r = update_cooldown(cooldown)
            result.update(r)
            has_update = True

        if not has_update:
            raise ValidationError(
                'At least one of threshold or cooldown_hours must be provided',
                'body'
            )
    except ValidationError as e:
        return error_response(e, 400)

    return jsonify(result)


@api.route('/report/generate', methods=['POST'])
def report_generate():
    data = request.get_json(silent=True) or {}

    try:
        report_type = get_json_enum(data, 'type', VALID_REPORT_TYPES, default='weekly')
        period = get_json_str(data, 'period', min_len=1, max_len=64, default='default')
    except ValidationError as e:
        return error_response(e, 400)

    result = generate_report(report_type=report_type, period=period)
    return jsonify(result), 202


@api.route('/report/<task_id>', methods=['GET'])
def report_status(task_id):
    try:
        validate_str(task_id, 'task_id', min_len=8, max_len=64)
    except ValidationError as e:
        return error_response(e, 400)

    task = get_report_task(task_id)
    if not task:
        return jsonify({'error': 'Task not found', 'code': 'not_found'}), 404
    return jsonify(task)


@api.route('/reports/<filename>', methods=['GET'])
def serve_report(filename):
    try:
        validate_str(filename, 'filename', min_len=5, max_len=128)
        if not filename.startswith('report_') or not filename.endswith('.pdf'):
            raise ValidationError('Invalid filename format', 'filename')
        if '..' in filename or '/' in filename or '\\' in filename:
            raise ValidationError('Invalid filename', 'filename')
    except ValidationError as e:
        return error_response(e, 400)

    token = request.args.get('token', '')
    if not token:
        return jsonify({'error': 'Token is required', 'code': 'missing_token'}), 401

    task_id = filename.replace('report_', '').replace('.pdf', '')

    if not verify_token(task_id, token):
        return jsonify({'error': 'Invalid or expired token', 'code': 'invalid_token'}), 403

    filepath = os.path.join(REPORT_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'Report not found', 'code': 'not_found'}), 404

    return send_from_directory(REPORT_DIR, filename, as_attachment=False)


@api.route('/import/users', methods=['POST'])
def import_users():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded', 'code': 'missing_file'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Empty filename', 'code': 'empty_file'}), 400

    content = file.read()
    if len(content) == 0:
        return jsonify({'error': 'Empty file', 'code': 'empty_file'}), 400
    if len(content) > 10 * 1024 * 1024:
        return jsonify({'error': 'File too large (max 10MB)', 'code': 'file_too_large'}), 400

    result = import_users_csv(content)
    if not result.get('success'):
        return jsonify(result), 400
    return jsonify(result)


@api.route('/import/events', methods=['POST'])
def import_events():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded', 'code': 'missing_file'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Empty filename', 'code': 'empty_file'}), 400

    content = file.read()
    if len(content) == 0:
        return jsonify({'error': 'Empty file', 'code': 'empty_file'}), 400
    if len(content) > 50 * 1024 * 1024:
        return jsonify({'error': 'File too large (max 50MB)', 'code': 'file_too_large'}), 400

    result = import_events_csv(content)
    if not result.get('success'):
        return jsonify(result), 400
    return jsonify(result)


@api.route('/import/orders', methods=['POST'])
def import_orders():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded', 'code': 'missing_file'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Empty filename', 'code': 'empty_file'}), 400

    content = file.read()
    if len(content) == 0:
        return jsonify({'error': 'Empty file', 'code': 'empty_file'}), 400
    if len(content) > 10 * 1024 * 1024:
        return jsonify({'error': 'File too large (max 10MB)', 'code': 'file_too_large'}), 400

    result = import_orders_csv(content)
    if not result.get('success'):
        return jsonify(result), 400
    return jsonify(result)


@api.route('/import/columns', methods=['GET'])
def import_columns():
    return jsonify(get_supported_columns())


@api.route('/scheduler/trial-check', methods=['POST'])
def trigger_trial_check():
    result = run_trial_check_now()
    return jsonify(result)


@api.route('/data/stats', methods=['GET'])
def data_stats():
    return jsonify({
        'users': len(storage.users),
        'orders': len(storage.orders),
        'events': len(storage.events),
        'trials': len(storage.trials),
        'referrals': len(storage.referrals),
        'legacy_funnels': len(storage.funnel_legacy),
        'report_tasks': len(storage.report_tasks),
    })
