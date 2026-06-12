#!/usr/bin/env python3
"""System health validator for LinkedIn DM Setter.

Runs every 4 hours. Validates:
1. DB schema integrity (all required tables exist)
2. DB file non-zero (not corrupted)
3. Persistent services running (webhook_server + cloudflared)
4. Webhook health endpoint responding 200
5. Throttle state within limits
6. No stage-0 messages with DM drafts (critical bug check)
7. Telegram poller offset file exists
8. Known relations state file exists
9. Pipeline stage distribution sanity
10. Stale drafts older than 24h flagged
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

PROFILE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROFILE_DIR, "data")
SCRIPTS_DIR = os.path.join(PROFILE_DIR, "scripts")
DB_PATH = os.path.join(DATA_DIR, "conversations.db")
THROTTLE_PATH = os.path.join(PROFILE_DIR, ".linkedin-throttle.json")
POLLER_OFFSET_PATH = os.path.join(DATA_DIR, "telegram_poller_offset.json")
KNOWN_RELATIONS_PATH = os.path.join(DATA_DIR, "known_relations.json")

sys.path.insert(0, SCRIPTS_DIR)
from db_schema import init_db, get_conn

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"

results = []
errors = []


def check(label: str, status: str, detail: str = ""):
    results.append({"check": label, "status": status, "detail": detail})


def main():
    now = datetime.now(timezone.utc).isoformat()
    print(f"== LinkedIn DM Setter - Health Check ({now}) ==\n")

    # ── 1. DB file exists and non-zero ──
    if os.path.exists(DB_PATH):
        size = os.path.getsize(DB_PATH)
        if size > 0:
            check("DB file exists", PASS, f"{size} bytes")
        else:
            check("DB file exists", FAIL, "0 bytes - corrupted or truncated")
            errors.append("DB file is 0 bytes")
    else:
        check("DB file exists", FAIL, "File not found")
        errors.append("DB file missing")

    # ── 2. DB schema integrity ──
    if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 0:
        try:
            init_db()
            conn = get_conn()
            tables = [
                r["name"]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            ]
            required = {"leads", "conversations", "messages", "funnel_stats"}
            missing = required - set(tables)
            if missing:
                check("DB schema", FAIL, f"Missing tables: {missing}")
                errors.append(f"DB missing tables: {missing}")
            else:
                extra = set(tables) - required - {"sqlite_sequence", "experiments"}
                extra_str = f" (extra: {extra})" if extra else ""
                check("DB schema", PASS, f"All required tables present{extra_str}")

            # Counts
            for t in sorted(required):
                cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                print(f"  {t}: {cnt} rows")

            # Stage distribution
            stages = conn.execute(
                "SELECT stage, status, COUNT(*) FROM conversations GROUP BY stage, status ORDER BY stage"
            ).fetchall()
            stage_counts = {f"stage={r[0]}/{r[1]}": r[2] for r in stages}
            stage_0_active = stage_counts.get("stage=0/active", 0)
            stage_1_plus = sum(
                v for k, v in stage_counts.items() if int(k.split("=")[1].split("/")[0]) >= 1
            )
            check("Pipeline stage balance", PASS, f"{stage_0_active} pending connect, {stage_1_plus} active")
            conn.close()
        except Exception as e:
            check("DB query", FAIL, str(e))
            errors.append(f"DB error: {e}")
    else:
        check("DB schema", FAIL, "Cannot check - DB file missing or empty")

    # ── 3. Persistent services ──
    try:
        result = subprocess.run(
            ["pgrep", "-f", "webhook_server.py"],
            capture_output=True, text=True, timeout=5
        )
        webhook_pid = result.stdout.strip()
        if webhook_pid:
            check("Webhook server", PASS, f"PID {webhook_pid}")
        else:
            check("Webhook server", FAIL, "Not running")
            errors.append("Webhook server not running")
    except Exception as e:
        check("Webhook server check", WARN, str(e))

    try:
        result = subprocess.run(
            ["pgrep", "-f", "cloudflared tunnel"],
            capture_output=True, text=True, timeout=5
        )
        cf_pid = result.stdout.strip()
        if cf_pid:
            check("Cloudflared tunnel", PASS, f"PID {cf_pid}")
        else:
            check("Cloudflared tunnel", FAIL, "Not running")
            errors.append("Cloudflared tunnel not running")
    except Exception as e:
        check("Cloudflared check", WARN, str(e))

    # ── 4. Webhook health endpoint ──
    try:
        result = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://localhost:8645/health"],
            capture_output=True, text=True, timeout=5
        )
        status_code = result.stdout.strip()
        if status_code == "200":
            check("Webhook health endpoint", PASS, "HTTP 200")
        else:
            check("Webhook health endpoint", FAIL, f"HTTP {status_code}")
            errors.append(f"Health endpoint returned {status_code}")
    except Exception as e:
        check("Webhook health check", FAIL, str(e))
        errors.append(f"Health check failed: {e}")

    # ── 5. Throttle state ──
    if os.path.exists(THROTTLE_PATH):
        try:
            with open(THROTTLE_PATH) as f:
                throttle = json.load(f)
            daily_total = 0
            for acc_id, data in throttle.get("accounts", {}).items():
                sends = [
                    s for s in data.get("sends", [])
                    if s.get("date") == datetime.now(timezone.utc).strftime("%Y-%m-%d")
                ]
                daily_total += len(sends)
            limit = 35  # global daily limit
            remaining = limit - daily_total
            if remaining < 0:
                check("Throttle limit", FAIL, f"{daily_total} sent today (over {limit} limit)")
                errors.append(f"Daily throttle exceeded: {daily_total}/{limit}")
            elif remaining < 5:
                check("Throttle limit", WARN, f"{daily_total} sent today, {remaining} remaining (low)")
            else:
                check("Throttle limit", PASS, f"{daily_total} sent today, {remaining} remaining")
        except Exception as e:
            check("Throttle check", WARN, str(e))
    else:
        check("Throttle file", WARN, "Not found - may not have started sending yet")

    # ── 6. Stage-0 DM draft check ──
    try:
        init_db()
        conn = get_conn()
        bad = conn.execute(
            "SELECT COUNT(*) FROM messages m JOIN conversations c ON m.conversation_id = c.id WHERE c.stage = 0 AND m.draft_text IS NOT NULL AND m.draft_text != ''"
        ).fetchone()[0]
        if bad > 0:
            check("Stage-0 DM guard", FAIL, f"{bad} DM drafts for stage-0 leads")
            errors.append(f"Stage-0 DM guard violation: {bad} drafts")
        else:
            check("Stage-0 DM guard", PASS, "No DM drafts for unconnected leads")

        # Check for stale notified drafts
        stale = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE status='notified' AND notified_at IS NOT NULL AND datetime(notified_at) < datetime('now', '-24 hours')"
        ).fetchone()[0]
        if stale > 0:
            check("Stale notified drafts", WARN, f"{stale} draft(s) older than 24h awaiting approval")
        else:
            check("Stale notified drafts", PASS, "None stale")
        conn.close()
    except Exception as e:
        check("Stage-0/stale check", WARN, str(e))

    # ── 7. Telegram poller offset file ──
    if os.path.exists(POLLER_OFFSET_PATH):
        try:
            with open(POLLER_OFFSET_PATH) as f:
                data = json.load(f)
            offset = data.get("offset", 0)
            check("Telegram poller offset", PASS, f"Offset: {offset}")
        except Exception as e:
            check("Telegram poller offset", WARN, f"Exists but unreadable: {e}")
    else:
        check("Telegram poller offset", WARN, "Missing - poller may not initialize correctly")

    # ── 8. Known relations state file ──
    if os.path.exists(KNOWN_RELATIONS_PATH):
        try:
            with open(KNOWN_RELATIONS_PATH) as f:
                data = json.load(f)
            acc_count = len(data)
            total_relations = sum(len(v.get("public_ids", [])) for v in data.values())
            check("Known relations state", PASS, f"{acc_count} accounts, {total_relations} tracked relations")
        except Exception as e:
            check("Known relations state", WARN, f"Exists but unreadable: {e}")
    else:
        check("Known relations state", WARN, "Missing - acceptance detector will cold-start")

    # ── Summary ──
    print(f"\n== Results ==")
    fail_count = 0
    warn_count = 0
    for r in results:
        icon = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠"}.get(r["status"], "?")
        print(f"  {icon} {r['check']}: {r['detail']}")
        if r["status"] == FAIL:
            fail_count += 1
        elif r["status"] == WARN:
            warn_count += 1

    status_str = "ALL CHECKS PASSED" if fail_count == 0 else f"{fail_count} FAIL(S)"
    print(f"\n=== {status_str} ({warn_count} warnings) ===")

    if errors:
        print("\n=== ERRORS TO ACTION ===")
        for e in errors:
            print(f"  - {e}")

    # Exit code: 0 = all pass, 1 = warnings, 2 = failures
    if fail_count > 0:
        sys.exit(2)
    elif warn_count > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
