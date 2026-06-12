# Health Check Baselines

Normal vs concerning output from `run_health_check.py`, poller output interpretation,
expected DB row counts for a healthy pipeline.

---

## DB Row Count Ranges (Healthy Pipeline)

| Table | Normal Range | Concerning | Notes |
|-------|-------------|------------|-------|
| `leads` | 100-300 | <50 (too few leads) or >500 (unlikely in early stages) | Grows with each prospecting run |
| `conversations` | = leads count | < leads = orphan leads, > leads = dupes | Every lead should have exactly 1 conversation |
| `messages` | 20-200 | <10 (no activity) or >500 (spam loop) | Grows with each drafted message. Most are still drafts. |
| `funnel_stats` | 0-row or weekly | >14 rows for daily runs = stats-spam | Aggregated weekly, not per cron tick |

**Baseline snapshot (2026-06-07):** 161 leads, 161 conversations, 45 messages, 0 funnel_stats.

## Pipeline Stage Distribution

### What a Healthy Distribution Looks Like

| Stage | Description | Target % | Current (2026-06-07) |
|-------|-------------|----------|----------------------|
| 0 | Not connected | 85-95% | 96.9% (156/161) |
| 1 | Opener drafted | 3-10% | 3.1% (5/161) |
| 2 | Reply received | 1-5% | 0% |
| 3+ | Active pipeline | 0.5-3% | 0% |

**Interpretation:**
- Stage 0 being >85% is normal for an early-stage funnel — most leads have been sourced but haven't accepted connection requests yet.
- Stage 1+ count (active conversations) is the leading indicator. Healthy growth: 1-3 new per day.
- If stage 0 drops below 70%, the funnel is maturing — expect more replies and bookings.
- If stage 1+ stays at 0 for 3+ days with no new drafts, the acceptance detector or draft generator may be stalled.

### Detecting Pipeline Blockages

| Pattern | Signal | Action |
|---------|--------|--------|
| Stage 1 count grows but stage 2 stays at 0 | No one is replying to openers | Kill opener variant, test new one |
| Stage 1 stays flat for 3+ days | No new drafts being generated | Check acceptance detector cron, check scraper health |
| Stage 0 count unchanged for 5+ days | No new connection requests being sent | Check throttle state, check connection sender cron |
| Active conversations == pending drafts | Funnel 100% blocked at Telegram gate — every active lead has a pending draft | Cedric must approve/reject to unblock. Re-notify with stale flag. |
| Notified drafts >0 with age >12h AND no stage 2+ conversations | Reply pipeline blocked — all active conversations are stuck at opener stage | All outbound is waiting on Telegram. No inbound expected until at least one opener is sent. |
| Notified drafts >3 with age >24h | Telegram gate blocked — Cedric not approving | Re-notify with stale flag |
| Notified drafts >5 with age >72h | System deadlock | Escalate — auto-park after 7d |

## Health Check Output: Normal vs Concerning

### Normal Output

```
✓ DB file exists: 192512 bytes
✓ DB schema: All required tables present
✓ Pipeline stage balance: 156 pending connect, 5 active
✓ Webhook server: PID 695979
✓ Cloudflared tunnel: PID 700470
✓ Webhook health endpoint: HTTP 200
⚠ Throttle limit: 33 sent today, 2 remaining (low)
✓ Stage-0 DM guard: No DM drafts for unconnected leads
✓ Stale notified drafts: None stale
✓ Telegram poller offset: Offset: 977625872
✓ Known relations state: 2 accounts, 1680 tracked relations

=== ALL CHECKS PASSED (1 warnings) ===
```

### Warning Patterns (exit code 1, still operational)

| Warning | Likely Cause | Action |
|---------|-------------|--------|
| `⚠ Throttle limit: 33/35 sent` | Near daily cap | Connection sender will pause. Normal — reverts after daily reset. |
| `⚠ Throttle limit: 35/35 sent` | Cap hit | No sends until daily rollover. Verify concurrency or limit. |
| `⚠ Stale notified drafts: 1 (24h+)` | Cedric hasn't approved yet | Normal — reminder is queued. Monitor at 72h+ |
| `⚠ Telegram poller offset: 0` | Fresh DB, no poller history | Normal for first run. Poller will set offset after first getUpdates. |
| `⚠ Called add_known_leads with None` | Singleton script glitch | Re-run health check. If persistent, restart services. |

### Failure Patterns (exit code 2, block operations)

| Failure | Likely Cause | Action |
|---------|-------------|--------|
| `✗ DB file does not exist` | Data dir not created | Run `init_db()` manually |
| `✗ DB file is empty (0 bytes)` | Schema never initialized | Run `init_db()` manually |
| `✗ Missing tables: {table_name}` | Schema migration needed | Check for `ALTER TABLE` migration scripts |
| `✗ No webhook server process` | Webhook server crashed | Start with `scripts/start_services.sh` |
| `✗ No cloudflared tunnel process` | Tunnel crashed | Restart cloudflared |
| `✗ Webhook health endpoint: Connection refused` | Server up but not serving | Check server logs |
| `✗ Stage-0 DM guard: {N} drafts for unconnected leads` | BUG — generator bypassed guard | Emergency — block sends, alert Cedric |
| `✗ Throttle state file not found` | Throttle tracker not initialized | Create throttle file manually |

## Poller Output Interpretation

### Normal Poller Runs

| Output | Meaning |
|--------|---------|
| `No new updates.` | No Telegram commands since last poll. Normal idle cycle. |
| `Processed: approve <id>` | Cedric approved a draft. System should auto-send. |
| `Processed: reject <id>` | Cedric rejected a draft. Message status updated. |
| `Processed: send` | Cedric triggered manual send of all approved messages. |

### Concerning Poller Output

| Output | Meaning | Action |
|--------|---------|--------|
| `HTTP 409 Conflict` | Stale poller instance holding connection | Kill stale process (see startup checklist step 3) |
| `Offset 0 — starting fresh` | Offset file missing or reset | May re-process old messages. Verify offset file exists. |
| `Chat not found` | Bot removed from chat | Re-add bot to chat or check bot token |
| Empty output / crash | Connection issue or bot token invalid | Verify TELEGRAM_BOT_TOKEN env var |
| `Unknown command: <text>` | Cedric typed something unexpected | Log it for reference — non-blocking |

## Throttle Baselines

| Metric | Normal | Warning | Critical |
|--------|--------|---------|----------|
| Daily sends | 20-30 | 33+ (under 5 remaining) | 35 (cap hit) |
| Daily sends (first week) | 5-15 | N/A | N/A (ramping up) |
| Daily sends (steady state) | 30-35 | 33+ | 35 |
| Consecutive days at cap | 0 | 1-2 | 3+ (need higher cap or reduce sends) |

When throttle shows "2 remaining" (33/35), this is expected near end-of-day activity.
The system should plan to hit 35 sends exactly — no more, no less.

## Baseline Record

**Created:** 2026-06-07
**Source:** First full health check after system recovery and schema migration (`notified_at` column added, cloudflared tunnel stabilized, webhook server PID known).
**Next baseline review:** After 50 new connections sent or 5 active conversations, whichever comes first.

### Trace: Truncated Draft Progression

This section documents truncated drafts that are stuck in `notified` status awaiting Cedric action. Per-row tracking is collapsed after 8 entries to avoid ballooning — the tracking doc at `linkedin-dm-setter-tracking.md` carries the live state every cron cycle.

| Draft | Lead | Created | Truncation | Target Text |
|-------|------|---------|------------|-------------|
| #48 | John Kitsmiller | 2026-06-07 ~14:35 UTC | ends "Opu?" | "...Claude Opus" (model name cut by scraper) |
| #50 | Ivan La Rosa | 2026-06-07 ~15:20 UTC | ends "sa?" | "...all of the sales..." (mid-word cutoff by scraper) |

**Origin:** Both from the same scraper batch (post commenters on influencer posts). The draft generator fed truncated personalization hooks into the prompt. The quality check was not wired into the approval gate pre-delivery.

**Aging trajectory:**

```
14:35  Draft #48 created (@ 0h)
19:00  Both drafts at ~4h — 1st frozen cycle detected
23:10  Both drafts at ~8h — 7th consecutive frozen run
04:37  Both drafts at ~14h — 52nd consecutive frozen run; 10h until 24h stale re-notify threshold
```

**Risk:** Both unapproved for 14h. At 24h, the stale re-notification logic should fire (target). At 7d, auto-park logic should fire (not yet implemented — see `linkedin-outreach` > Stale Draft Timeout). Without either, drafts sit forever and the pipeline is deadlocked.
