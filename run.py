import os
import sys
import time
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

if sys.platform == 'win32':
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.config import PORT, DEBUG
from app.seed import seed_all
from app.scheduler import init_scheduler


def main():
    print("=" * 60)
    print("  增长漏斗分析系统 - 启动中...")
    print("=" * 60)

    start_time = time.time()

    print("\n[1/3] Seeding sample data...")
    seed_all()

    print("\n[2/3] Initializing Flask app...")
    app = create_app()

    print("\n[3/3] Starting scheduler...")
    try:
        init_scheduler()
    except Exception as e:
        print(f"  Warning: Scheduler init failed: {e}")

    elapsed = time.time() - start_time
    print(f"\n[OK] System ready in {elapsed:.1f}s")
    print(f"  - Port: {PORT}")
    print(f"  - Debug: {DEBUG}")
    print(f"  - API base: http://localhost:{PORT}/api")
    print(f"\nPress Ctrl+C to stop.\n")

    app.run(host='0.0.0.0', port=PORT, debug=DEBUG, use_reloader=False)


if __name__ == '__main__':
    main()
