# Pipeline Diagnostics: 2026-06-07 Session

## Context

Cron run of the Telegram approval poller on Sunday June 7, 2026. This session
produced the first full post-action inspection after system stabilization
(post cloudflared/webhook server rebuild, `notified_at` column migration).

## Raw Post-Action Inspection Output (22:14 UTC — First Full Inspection)

```
Stage 0: 156 conversations
Stage 1: 5 conversations
Total: 161

Notified Draft #50 | Ivan La Rosa (Open) | age: 7.1h
  hey Ivan, saw you on Jeb Blount's post about Big gratitude shout out to all of the sa?
Notified Draft #48 | John Kitsmiller (Open) | age: 7.9h
  hey John, saw you on Vanesa Ponce's post about I built a Fractional SDR with Claude Opu?

sent: 43
notified: 2
```

## Sustained Freeze Tracking

This session extended across 7 consecutive cron runs (19:00, 19:30, 20:59, 21:37, 22:14, 23:01, 23:10 UTC)
with **zero change** across all of them:

| Run | Replies | Stage Advances | New Drafts | Status | Age of #48 | Age of #50 |
|-----|---------|---------------|------------|--------|------------|------------|
| 19:00 | 0 | 0 | 0 | Frozen | ~4h | ~3.5h |
| 19:30 | 0 | 0 | 0 | Frozen | ~4.5h | ~4h |
| 20:59 | 0 | 0 | 0 | Frozen | ~6h | ~5.5h |
| 21:37 | 0 | 0 | 0 | Frozen | ~7h | ~6.5h |
| 22:14 | 0 | 0 | 0 | Frozen | ~7.8h | ~7.1h |
| 23:01 | 0 | 0 | 0 | Frozen | ~8.4h | ~7.7h |
| 23:10 | 0 | 0 | 0 | Frozen | ~8.6h | ~7.8h |

**All 7 runs:** Same 156 stage 0, same 5 stage 1, same 43 sent, same 2 notified,
same truncated drafts. At 23:10, both drafts still <24h old (approaching the stale
re-notification threshold documented in `linkedin-outreach`).

### How to Detect a Sustained Freeze (Diagnostic Pattern)

Compare the current post-action inspection output against the **previous run's
stage distribution**. Each cron run is an isolated session — there is no shared
memory between runs. Use `session_search()` to retrieve the prior run's reported
state.

**Recommended query:**
```
session_search(query="sustained freeze post_action_inspection stage_0 stage_1", limit=3)
```

The match snippet will contain the previous run's assistant report with stage
counts, notify draft IDs, and the freeze run count (e.g. "6 consecutive runs").
Extract the freeze count from that text. If the returned sessions predate the
freeze entirely (no "SUSTAINED FREEZE" pattern in the anchor message), the
freeze is new — start counting from 1.

For further refinement, scroll into the nearest matched session:
```
session_search(session_id="...", around_message_id=..., window=10)
```
to see the full assistant report text with stage numbers and draft details.

If ALL of these are true for the 3rd+ consecutive run:

1. `stage_0` count unchanged
2. `stage_1+` count unchanged
3. `sent` message count unchanged
4. `notified` draft IDs unchanged (same drafts, same leads)
5. This is the 3rd+ consecutive run with all of the above

**Reporting treatment:**
- Run 1-2: Normal idle. Report normally.
- Run 3+: Flag as "⚠️ SUSTAINED FREEZE — N consecutive runs without change."
  Include the freeze count to distinguish it from a normal idle cycle.
- Run 5+: Add a note about estimated freeze duration (from earliest notified_at
  timestamp to current time).

**Example freeze report:**
```
⚠️ SUSTAINED FREEZE — 6 consecutive runs without change
  Frozen since ~15:00 UTC (~8h ago)
  Same 2 drafts (#48 John Kitsmiller, #50 Ivan La Rosa) pending
  No new replies across 5 active stage-1 conversations
  All pipeline progress blocked at Telegram gate
```

**When to escalate:**
- 24h freeze (12+ runs): Re-notify Cedric with stale flag
- 72h freeze (36+ runs): Escalate with "⛔ STALE DRAFT — 3+ days old" burst
- 7d freeze (84+ runs): Auto-park leads, shut down the pipeline, alert via Telegram

## Session-Level Observations

### Truncation Confirmation (both drafts blocked)

| Draft | Lead | Hook Source | Truncation | Root Cause |
|-------|------|-------------|------------|------------|
| #48 | John Kitsmiller | Vanesa Ponce post comment | "Claude Opu?" vs "Claude Opus" | Comment text truncated by LinkedIn's "see more" preview |
| #50 | Ivan La Rosa | Jeb Blount post comment | "of the sa?" vs mid-sentence cut | Comment text truncated — "shout out to all of the sales..." |

**Confirmed root cause:** Both hooks were scraped from LinkedIn post comments,
not full post text. Comments are structurally shorter and more likely to carry
truncation artifacts from LinkedIn's "show more" preview. The scraper captured
the truncated preview before expanding to full content.

**Ongoing risk:** Any hook sourced from a comment (not a post or profile) on
LinkedIn is at higher risk of truncation. The draft generator's prompt feeds
the raw hook text — it doesn't check for truncation before generating.

### Draft Aging Pattern (Tracked Over 8+ Hours)

Both drafts aged from ~4h to ~8h across the 6 runs with zero action. This is
the first evidence of the stale-draft-aging deadlock documented in
`linkedin-outreach` (> Stale Draft Timeout, marked "NOT YET IMPLEMENTED"):

- At 24h: no re-notification would fire (gap confirmed)
- At 72h+: no escalation would fire (gap confirmed)
- At 7d+: no auto-park would fire (gap confirmed)

The system runs, poller returns "No new updates," but the pipeline makes zero
progress. This is the documented deadlock state.

### Pipeline Iceberg Ratio

156 stage 0 : 5 stage 1+ = 96.9% / 3.1%

This is the "Massive Iceberg" pattern — more than 95% of all sourced leads
have not yet accepted connection requests. This is expected for early pipeline
build (first ~2 weeks of sourcing) but would become concerning if sustained
past 3 weeks without a growth trend in stage-1 headcount.

### Poller Idle State

The poller returned "No new updates." This is the expected default for most
cron runs — Cedric is not actively responding to Telegram at any given moment.
"Idle" does not mean "broken." The pipeline is in its normal wait-for-Cedric
state.

**Important distinction:** A single idle poller run is normal. 6 consecutive
idle runs with zero change constitutes a **sustained freeze** — the pipeline
state is identical across every run, which is different from sporadic idle
cycles that occasionally show progress.

### Health Check Warning

```
⚠ Throttle limit: 33 sent today, 2 remaining (low)
```

At 33/35 daily sends, the system was nearing the daily cap but had not hit it.
This is a "proceed with caution" state — the connection sender cron can run
but should be conservative. All other health checks passed clean.

## Cross-References

- Truncated hook detection: `linkedin-outreach` > references/truncated-hook-patterns.md
- Health check baselines: `linkedin-setter` > references/health-check-baselines.md
- Stale draft timeout (gap): `linkedin-outreach` > SKILL.md > Stale Draft Timeout
- Post-action inspection script: `linkedin-setter` > scripts/post_action_inspection.py
- Draft quality check script: `linkedin-outreach` > scripts/check_draft_quality.py
- Sustained freeze: This document > Sustained Freeze Tracking
