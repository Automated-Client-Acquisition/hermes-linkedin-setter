#!/usr/bin/env python3
"""
Post-action pipeline inspection for LinkedIn DM Setter cron runs.

Run after the poller (or any action script) completes to capture:
  - Pipeline stage distribution
  - Notified drafts with lead name, stage, age, stale flags
  - Message status distribution

Usage:
  cd /root/.hermes/profiles/linkedin-setter && \
  PYTHONPATH=scripts python3 skills/linkedin-setter/scripts/post_action_inspection.py

Output: JSON (parsable) + formatted summary (stdout)
"""

import json
import sys
from datetime import datetime, timezone

from db_schema import init_db, get_conn


def datetime_or_none(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def age_hours(dt: datetime | None) -> float | None:
    if dt is None:
        return None
    return (datetime.now(timezone.utc) - dt).total_seconds() / 3600


def stale_label(age_h: float | None) -> str:
    if age_h is None:
        return "?"
    if age_h > 168:  # 7 days
        return f"⛔ {age_h / 24:.0f}d STALE"
    if age_h > 72:  # 3 days
        return f"⛔ {age_h / 24:.0f}d old — escalate"
    if age_h > 24:
        return f"⚠ {age_h / 24:.1f}d old — re-notify"
    return f"{age_h:.1f}h"


def run_inspection() -> dict:
    init_db()
    c = get_conn()

    # --- Pipeline stage distribution ---
    stages_raw = c.execute(
        "SELECT stage, COUNT(*) as cnt FROM conversations GROUP BY stage ORDER BY stage"
    ).fetchall()
    stage_distribution = {str(r["stage"]): r["cnt"] for r in stages_raw}

    # --- Notified drafts pending approval ---
    notified_raw = c.execute("""
        SELECT m.id, m.draft_text, m.created_at, m.notified_at,
               l.full_name AS lead_name, c.stage, c.stage_name
        FROM messages m
        JOIN conversations c ON m.conversation_id = c.id
        LEFT JOIN leads l ON c.lead_id = l.id
        WHERE m.status = 'notified'
        ORDER BY m.created_at DESC
    """).fetchall()

    notified_drafts = []
    for d in notified_raw:
        notified_dt = datetime_or_none(d["notified_at"])
        ah = age_hours(notified_dt)
        notified_drafts.append({
            "id": d["id"],
            "lead_name": d["lead_name"] or "?",
            "stage": d["stage"],
            "stage_name": d["stage_name"] or f"stage {d['stage']}",
            "age_hours": round(ah, 1) if ah is not None else None,
            "stale_label": stale_label(ah),
            "text_snippet": (d["draft_text"] or "")[:100],
            "created_at": d["created_at"],
            "notified_at": d["notified_at"],
        })

    # --- Message status distribution ---
    msg_status_raw = c.execute(
        "SELECT status, COUNT(*) as cnt FROM messages GROUP BY status ORDER BY cnt DESC"
    ).fetchall()
    msg_status_distribution = {r["status"]: r["cnt"] for r in msg_status_raw}

    c.close()

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage_distribution": stage_distribution,
        "total_conversations": sum(stage_distribution.values()),
        "notified_drafts": notified_drafts,
        "notified_count": len(notified_drafts),
        "message_status_distribution": msg_status_distribution,
    }


def print_summary(data: dict) -> None:
    print("=== Pipeline Stage Distribution ===")
    for stage_str, cnt in sorted(data["stage_distribution"].items(), key=lambda x: int(x[0])):
        print(f"  Stage {stage_str}: {cnt} conversations")
    print(f"  Total: {data['total_conversations']}")

    print()
    print(f"=== Notified Drafts Pending Approval ({data['notified_count']}) ===")
    if not data["notified_drafts"]:
        print("  None")
    else:
        for d in data["notified_drafts"]:
            print(f"  Draft #{d['id']} | {d['lead_name']} ({d['stage_name']}) | age: {d['stale_label']}")
            print(f"    {d['text_snippet']}")
        stale = [d for d in data["notified_drafts"] if d["age_hours"] is not None and d["age_hours"] > 24]
        if stale:
            print()
            for d in stale:
                print(f"  ⚠ STALE: Draft #{d['id']} ({d['lead_name']}) — {d['stale_label']}")

    print()
    print("=== Message Status Distribution ===")
    for status, cnt in data["message_status_distribution"].items():
        print(f"  {status}: {cnt}")


if __name__ == "__main__":
    data = run_inspection()
    if "--json" in sys.argv:
        print(json.dumps(data, indent=2))
    else:
        print_summary(data)
