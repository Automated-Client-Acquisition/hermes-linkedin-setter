#!/usr/bin/env python3
"""
Consolidated Startup Check — Steps 1-5 of linkedin-setter startup checklist.

Runs these checks in a single call:
  1. DB schema: init tables, check notified_at column, backfill NULL timestamps
  2. Telegram poller offset file: verify exists, create if missing
  3. Stale poller instances: check for conflicting ps aux processes
  4. Throttle state: read .linkedin-throttle.json, report remaining
  5. Summary counts: leads, conversations by stage, message status

Usage:
  cd /root/.hermes/profiles/linkedin-setter && PYTHONPATH=scripts python3 \\
    skills/linkedin-setter/scripts/startup_check.py

Exit codes:
  0 = all checks passed
  1 = warnings only (e.g., throttle low, first-run offset)
  2 = failures (blocking — DB missing, schemaless, throttle file absent)

Output: human-readable text by default. Add --json for JSON.
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

PROFILE_ROOT = '/root/.hermes/profiles/linkedin-setter'
SCRIPTS_DIR = os.path.join(PROFILE_ROOT, 'scripts')
sys.path.insert(0, SCRIPTS_DIR)

OUTPUT_MODE = 'json' if '--json' in sys.argv else 'text'


def emit(data):
    if OUTPUT_MODE == 'json':
        print(json.dumps(data, indent=2, default=str))
    else:
        if isinstance(data, dict):
            # Flatten for human-readable output
            checks = data.get('checks', data)
            for k, v in checks.items():
                if isinstance(v, dict):
                    print(f"\n--- {k.upper()} ---")
                    for sk, sv in v.items():
                        print(f"  {sk}: {sv}")
                else:
                    print(f"  {k}: {v}")
        else:
            print(data)


def count_sends_today(throttle):
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    total = 0
    for acc_data in throttle.get('accounts', {}).values():
        for s in acc_data.get('sends', []):
            if s.get('date') == today:
                total += 1
    return total


# ── checks ───────────────────────────────────────────────────────

def check_db():
    from db_schema import init_db, get_conn
    init_db()
    conn = get_conn()
    tables = [
        r['name']
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    ]
    required = {'leads', 'conversations', 'messages', 'funnel_stats'}
    missing = required - set(tables)

    cols = [r['name'] for r in conn.execute("PRAGMA table_info(messages)").fetchall()]
    migrated = False
    if 'notified_at' not in cols:
        conn.execute("ALTER TABLE messages ADD COLUMN notified_at TEXT")
        conn.commit()
        migrated = True

    null_count = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE status='notified' AND notified_at IS NULL"
    ).fetchone()[0]
    if null_count > 0:
        conn.execute(
            "UPDATE messages SET notified_at = created_at "
            "WHERE status='notified' AND notified_at IS NULL"
        )
        conn.commit()

    return {
        'status': 'fail' if missing else 'pass',
        'tables': tables,
        'missing_tables': list(missing),
        'notified_at_migrated': migrated,
        'notified_at_backfilled': null_count,
    }


def check_offset_file():
    path = os.path.join(PROFILE_ROOT, 'data', 'telegram_poller_offset.json')
    created = False
    offset = None
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
            offset = data.get('offset', None)
        except (json.JSONDecodeError, OSError):
            offset = 'corrupt'
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump({"offset": 0}, f)
        created = True
        offset = 0
    return {
        'status': 'pass' if offset is not None else 'fail',
        'offset': offset,
        'created': created,
    }


def check_stale_pollers():
    result = subprocess.run(
        ['ps', 'aux'], capture_output=True, text=True, timeout=10
    )
    lines = [
        l.strip()
        for l in result.stdout.split('\n')
        if 'telegram_approval_poller' in l and 'grep' not in l
    ]
    return {
        'status': 'warn' if lines else 'pass',
        'count': len(lines),
    }


def check_throttle():
    path = os.path.join(PROFILE_ROOT, '.linkedin-throttle.json')
    if not os.path.exists(path):
        return {'status': 'fail', 'error': 'throttle file not found'}
    try:
        with open(path) as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        return {'status': 'fail', 'error': str(e)}

    sends_today = count_sends_today(data)
    cap = 35
    remaining = cap - sends_today
    status = 'pass' if remaining >= 5 else 'warn'
    return {
        'status': status,
        'sends_today': sends_today,
        'daily_cap': cap,
        'remaining': remaining,
    }


def check_summary():
    from db_schema import get_conn
    conn = get_conn()
    c = conn.cursor()

    c.execute(
        "SELECT stage, COUNT(*) as count FROM conversations "
        "WHERE status='active' GROUP BY stage ORDER BY stage"
    )
    stages = {f"stage_{r['stage']}": r['count'] for r in c.fetchall()}
    stage_0 = sum(v for k, v in stages.items() if k == 'stage_0')
    stage_1plus = sum(v for k, v in stages.items() if k != 'stage_0')

    c.execute(
        "SELECT status, COUNT(*) as count FROM messages "
        "WHERE direction='outbound' GROUP BY status"
    )
    msg_statuses = {r['status']: r['count'] for r in c.fetchall()}

    return {
        'total_leads': conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0],
        'stage_0': stage_0,
        'stage_1plus': stage_1plus,
        'stage_distribution': stages,
        'message_status': msg_statuses,
    }


# ── run ──────────────────────────────────────────────────────────

def run_all():
    ts = datetime.now(timezone.utc)
    db = check_db()
    offset = check_offset_file()
    pollers = check_stale_pollers()
    throttle = check_throttle()
    summary = check_summary()

    statuses = [db['status'], offset['status'], pollers['status'], throttle['status']]
    if 'fail' in statuses:
        overall, exit_code = 'fail', 2
    elif 'warn' in statuses:
        overall, exit_code = 'warn', 1
    else:
        overall, exit_code = 'pass', 0

    result = {
        'run_at': ts.isoformat(),
        'profile_root': PROFILE_ROOT,
        'overall': overall,
        'exit_code': exit_code,
        'checks': {
            'db_schema': db,
            'offset_file': offset,
            'stale_pollers': pollers,
            'throttle': throttle,
            'summary': summary,
        }
    }
    emit(result)
    return exit_code


if __name__ == '__main__':
    sys.exit(run_all())
