from flask import Blueprint, jsonify, request, send_from_directory
import os

from app.config import PORT, FUNNEL_VERSION, REPORT_DIR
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

api = Blueprint('api', __name__)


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
    data = get_legacy_funnel(version)
    if not data:
        return jsonify({'error': 'Version not found'}), 404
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
    result = segment_by_time_window(window)
    return jsonify(result)


@api.route('/segment/compare', methods=['GET'])
def compare_segments():
    dimension = request.args.get('dimension', 'channel')
    metric = request.args.get('metric', 'pay')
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
    weeks = int(request.args.get('weeks', 12))
    result = cohort_analysis(weeks=weeks)
    return jsonify(result)


@api.route('/cohort/summary', methods=['GET'])
def get_cohort_summary():
    return jsonify(cohort_summary())


@api.route('/impact/feature-importance', methods=['GET'])
def get_feature_importance():
    top_n = int(request.args.get('top_n', 10))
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
    hours = int(request.args.get('hours', 24))
    return jsonify(get_alert_history(hours=hours))


@api.route('/anomaly/config', methods=['POST'])
def anomaly_config():
    data = request.get_json() or {}
    result = {}
    if 'threshold' in data:
        r = update_threshold(data['threshold'])
        result.update(r)
    if 'cooldown_hours' in data:
        r = update_cooldown(data['cooldown_hours'])
        result.update(r)
    return jsonify(result)


@api.route('/report/generate', methods=['POST'])
def report_generate():
    data = request.get_json() or {}
    report_type = data.get('type', 'weekly')
    period = data.get('period', 'default')
    result = generate_report(report_type=report_type, period=period)
    return jsonify(result), 202


@api.route('/report/<task_id>', methods=['GET'])
def report_status(task_id):
    task = get_report_task(task_id)
    if not task:
        return jsonify({'error': 'Task not found'}), 404
    return jsonify(task)


@api.route('/static/reports/<filename>', methods=['GET'])
def serve_report(filename):
    token = request.args.get('token', '')
    task_id = filename.replace('report_', '').replace('.pdf', '')

    if not verify_token(task_id, token):
        return jsonify({'error': 'Invalid or expired token'}), 403

    filepath = os.path.join(REPORT_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({'error': 'Report not found'}), 404

    return send_from_directory(REPORT_DIR, filename, as_attachment=False)


@api.route('/import/users', methods=['POST'])
def import_users():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    file = request.files['file']
    content = file.read()
    result = import_users_csv(content)
    if not result.get('success'):
        return jsonify(result), 400
    return jsonify(result)


@api.route('/import/events', methods=['POST'])
def import_events():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    file = request.files['file']
    content = file.read()
    result = import_events_csv(content)
    if not result.get('success'):
        return jsonify(result), 400
    return jsonify(result)


@api.route('/import/orders', methods=['POST'])
def import_orders():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    file = request.files['file']
    content = file.read()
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
