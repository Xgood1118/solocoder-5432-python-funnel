from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app import storage
from app.config import FUNNEL_VERSION, LEGACY_VERSIONS, TRIAL_DAYS

scheduler = None


def init_scheduler():
    global scheduler
    if scheduler:
        return scheduler

    scheduler = BackgroundScheduler(timezone='Asia/Shanghai')

    scheduler.add_job(
        check_trial_expirations,
        trigger=CronTrigger(hour=2, minute=0),
        id='trial_expiration_check',
        name='Trial expiration daily check',
        replace_existing=True,
    )

    scheduler.add_job(
        archive_legacy_funnel,
        trigger=CronTrigger(day_of_week='mon', hour=3, minute=0),
        id='funnel_archive',
        name='Weekly funnel archive',
        replace_existing=True,
    )

    scheduler.start()
    print("[Scheduler] Started. Trial check at 02:00 daily, funnel archive weekly Mon 03:00.")
    return scheduler


def check_trial_expirations():
    print("[Scheduler] Checking trial expirations...")
    now = datetime.now().timestamp()
    expired_count = 0
    converted_count = 0

    for trial_id, trial in storage.trials.items():
        if trial['status'] != 'active':
            continue
        if trial['end_time'] <= now:
            user = storage.users.get(trial['user_id'])
            if user and user.get('is_paid'):
                trial['status'] = 'converted'
                converted_count += 1
            else:
                trial['status'] = 'expired'
                expired_count += 1

    print(f"[Scheduler] Trial check complete. Expired: {expired_count}, Converted: {converted_count}")
    return {'expired': expired_count, 'converted': converted_count}


def archive_legacy_funnel():
    print("[Scheduler] Archiving funnel data...")
    from app.funnel import calculate_funnel
    try:
        current_funnel = calculate_funnel()
        version = f"{FUNNEL_VERSION}_{datetime.now().strftime('%Y%m%d')}"
        storage.save_funnel_legacy(version, {
            'funnel_data': current_funnel,
            'archived_at': datetime.now().isoformat(),
            'version': version,
        })
        print(f"[Scheduler] Funnel archived as {version}")
        return version
    except Exception as e:
        print(f"[Scheduler] Funnel archive failed: {e}")
        return None


def get_legacy_versions():
    return list(storage.funnel_legacy.keys())


def get_legacy_funnel(version):
    return storage.funnel_legacy.get(version)


def run_trial_check_now():
    return check_trial_expirations()
