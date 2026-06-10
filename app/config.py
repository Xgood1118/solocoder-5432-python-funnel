import os
from datetime import datetime, timedelta
import random
import string
import hashlib

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PORT = int(os.environ.get('FUNNEL_PORT', 5000))
DEBUG = os.environ.get('FUNNEL_DEBUG', 'true').lower() == 'true'
SECRET_KEY = os.environ.get('FUNNEL_SECRET_KEY', 'funnel-secret-key-2024')

REPORT_DIR = os.path.join(BASE_DIR, 'static', 'reports')
os.makedirs(REPORT_DIR, exist_ok=True)

FUNNEL_STEPS = ['visit', 'register', 'activate', 'trial', 'pay', 'renew', 'refer']
FUNNEL_STEP_NAMES = {
    'visit': '访问',
    'register': '注册',
    'activate': '激活',
    'trial': '试用',
    'pay': '付费',
    'renew': '续费',
    'refer': '推荐'
}

CHANNELS = ['自然搜索', '付费投放', '口碑推荐', '信息流广告', '应用商店搜索']
DEVICES = ['iOS', 'Android', 'Web', 'H5', '小程序']
USER_TYPES = ['新用户', '老用户', '付费用户', '会员用户', '企业用户']
TIME_WINDOWS = ['首日', '7日', '30日', '90日']

TRIAL_DAYS = 14
ATTRIBUTION_WINDOW_DAYS = 30
DEVICE_MERGE_WINDOW_DAYS = 90

ANOMALY_THRESHOLD = 0.20
ANOMALY_COOLDOWN_HOURS = 6

SEED_USERS = 5000
SEED_ORDERS = 800
SEED_EVENTS = 200000

ACTIVATION_EVENT = 'create_project'

FUNNEL_VERSION = 'v3'
LEGACY_VERSIONS = ['v1', 'v2']

CITIES = ['北京', '上海', '广州', '深圳', '杭州', '成都', '武汉', '南京', '西安', '重庆']

random.seed(42)
