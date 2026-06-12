---
name: linkedin-crm
description: "Conversation tracking, stage management, and follow-up triage for LinkedIn DM Setter."
version: 1.4.0
platform: linux
metadata:
  hermes:
    tags: [linkedin, crm, tracking, conversations]
---

# LinkedIn CRM Hygiene

## Conversation State Machine

Every conversation has a stage (0-8). Stage advances only when exit condition is met.

| Stage | Name | Exit Condition |
|-------|------|----------------|
| 0 | Connect | Connection accepted |
| 1 | Open | Reply with substance |
| 2 | Filter Intent | Know their funnel stage |
| 3 | Diagnose | Prospect states problem in own words |
| 4 | Frame | Curious what a fix looks like |
| 5 | Qualify | Confirmed fit + active interest |
| 6 | Earn the Right | Signal they want help |
| 7 | Book | Call booked |
| 8 | Nurture | Show-up confirmed |

## Stage Management Rules

1. **NEVER message a lead at stage 0.** Stage 0 means the connection request has not been accepted. Sending a DM to a stage-0 lead is a critical bug that wastes Unipile sends and damages Cedric's reputation.
   - Enforce in `queue_draft()`: query `conversations.stage` before INSERT, block if `stage == 0`
   - Enforce in `generate_draft()`: raise ValueError if `conv['stage'] == 0`
   - Enforce in `send_approved_via_unipile()`: double-check `conv['stage']` and verify `network_distance == 'FIRST_DEGREE'` via Unipile API before every send
   - **Known gap: `get_pending_drafts()` doesn't filter stage 0.** The function in `db_schema.py` fetches all `draft`/`notified` outbound messages with no join on `conversations.stage` — only message status is checked. This means stage-0 drafts can still be queued and sent to Telegram for approval. The send layer blocks them, but they still reach Telegram (wasting a notification slot) and leave `draft_text` artifact rows that fire the health check guard. Fix: add `AND c.stage >= 1` to `get_pending_drafts()`, or auto-reject stage-0 drafts in `queue_drafts_for_approval()` before Telegram delivery.

2. Never skip stages. Advance only when exit condition is met.
3. If prospect goes cold at any stage, park in nurture list after 2 follow-ups.
4. If prospect asks to connect later, park with a follow-up date.
5. If prospect is disqualified, record reason and close conversation.
6. If prospect re-engages after park, resume from last stage.

7. **Verify FIRST_DEGREE before promoting any lead from stage 0 to stage 1.** The `/users/relations` endpoint can return profiles at any network distance (SECOND_DEGREE, pending invites, out-of-network), not just confirmed 1st-degree connections. Always confirm with a direct profile lookup before advancing.
   - Check `network_distance == 'FIRST_DEGREE'` via `GET /users/{public_id}` before calling `advance_stage()`.
   - If SECOND_DEGREE or API error: do NOT advance. Log the skip with the actual distance value, then continue.
   - `connected_at` IS NOT NULL does NOT mean "accepted." The connection sender sets `connected_at` when a request is SENT, not when it's accepted. The detector must re-verify independently.
   - Enforce at the detector layer, not just at the send layer. Stage 1 is the first point where DMs are drafted — any false positive at this stage produces a draft for an unconnected lead.

## Follow-up Cadence

| Stage | Follow-up Timing | Max Follow-ups |
|-------|-----------------|----------------|
| 0 (Connect) | No follow-up (just wait) | 0 |
| 1 (Open) | 3 days after no reply | 2 |
| 2-5 (Active) | 2-3 days after last message | 2 |
| 6-7 (Booking) | 1-2 days | 3 |
| 8 (Nurture) | 24h before call | 1 |

## Disqualification Reasons

Record one of:
- not_decision_maker
- not_running_outbound
- not_service_business
- no_pain_visible
- bad_fit (other)
- requested_no_contact
- competitor
- already_client

## Database Integrity: Schema-First Check

Before any CRM operation, verify the DB has the expected schema. The DB file can exist as a 0-byte file with no tables (fresh profile, corrupted DB, or partial cleanup). A query against a schema-less DB returns an empty table list, which looks like "no leads" — not an error — and causes silent data loss.

**Check at startup of every CRM script:**

```python
from scripts.db_schema import init_db, get_conn
init_db()  # idempotent — safe to call repeatedly
c = get_conn()
tables = [r['name'] for r in c.execute(
    "SELECT name FROM sqlite_master WHERE type='table'"
).fetchall()]
required = {'leads', 'conversations', 'messages', 'funnel_stats'}
missing = required - set(tables)
if missing:
    raise RuntimeError(f'DB missing tables: {missing}. init_db() may have failed.')
```

Common failure mode: the DB file is owned by root but the cron runs as a different user, or the file was truncated by a crash during a WAL checkpoint.

## Database Query Pitfalls

**`sqlite3.Row` objects are read-only.** A `TypeError: 'sqlite3.Row' object does not support item assignment` fires when trying to add computed fields to a fetched row. This commonly hits during post-action pipeline inspection — aging stale drafts, scoring replies, enriching rows with calculated values.

**Fix — convert to `dict()` before mutating:**
```python
for row in c.fetchall():
    r = dict(row)  # Convert to mutable dict
    r['age_hours'] = (now - r['notified_at']).total_seconds() / 3600  # ✓
```

Do this early in the loop, before any field access or condition check. Accessing via `r['key']` works on both `Row` and `dict`, so downstream code is unaffected.

**Common location:** Post-action pipeline inspection in `linkedin-setter` startup checklist step 7 (stale draft aging), and any script that enriches fetched rows before reporting.

**`connected_at` field has dual meaning.** The connection sender (`send_connections.py`) sets `connected_at = now` when it SENDS a connection request. The acceptance detector also sets `connected_at = now` when it DETECTS an acceptance. These are different events with the same field, which makes diagnosis confusing:

- A lead with `connected_at IS NOT NULL AND stage = 0` means: request was sent, still pending acceptance.
- A lead with `connected_at IS NOT NULL AND stage >= 1` means: detector promoted them, but may be a false positive (logged at promotion time, not re-verified).

**When inspecting connected_at during a false positive investigation:**
```python
import sqlite3
conn = sqlite3.connect('data/conversations.db')
c = conn.cursor()
# Check which leads at stage 1+ are actually 1st-degree
c.execute("""
    SELECT l.full_name, l.linkedin_url, l.connected_at, c.stage
    FROM conversations c
    JOIN leads l ON l.id = c.lead_id
    WHERE c.stage >= 1
    ORDER BY c.updated_at DESC
""")
# Then verify each via Unipile: GET /users/{public_id}
# check network_distance == 'FIRST_DEGREE'
```
The only definitive check is the Unipile profile endpoint. Never trust the DB `connected_at` or stage number alone when diagnosing acceptance issues.

**`m.*` Column Name Collision with JOINed Tables.** When a SELECT uses `m.*` and also explicitly selects a column from a JOINed table that shares the SAME name, `sqlite3.Row` keeps the FIRST occurrence in the result set — the one from `m.*` — NOT the explicitly-named one from the JOINed table. This is counterintuitive (most SQL users expect the later column to overwrite the earlier one in a dict).

**Symptom:** `get_pending_drafts()` used `SELECT m.*, c.account_id`. Both `messages` and `conversations` have an `account_id` column. `m.*` returns `m.account_id` first (often NULL for old messages). `c.account_id` comes second in the result set. `sqlite3.Row` picks the FIRST `account_id` value — the NULL from messages. So `draft.get('account_id')` returned `None` even though the conversation had a valid account_id.

**Fix — use COALESCE and explicit column list:**
```sql
-- BAD: m.* makes duplicates unresolvable
SELECT m.*, c.account_id, c.lead_id

-- GOOD: explicit columns + COALESCE for the conflicting field
SELECT m.id, m.conversation_id, m.direction, m.stage, m.draft_text,
       m.approved_text, m.sent_text, m.status, m.opener_variant,
       m.sent_at, m.approved_at, m.created_at, m.notified_at,
       COALESCE(c.account_id, m.account_id) as account_id,
       c.lead_id, c.stage as conv_stage
```

**Pattern for any query with conflicting column names across JOINs:**
1. Identify which columns exist in BOTH tables involved in the JOIN
2. For each conflicting column, decide which table's value should win
3. Replace `SELECT t1.*` with an explicit column list for t1
4. Use `COALESCE(t2.col, t1.col)` to pick the winner, or drop one side entirely
5. For non-conflicting columns from t2, just alias them (e.g., `c.stage as conv_stage`)

**Prevention:** Before writing a JOIN query that uses `SELECT t1.*`, run `PRAGMA table_info(t1)` and `PRAGMA table_info(t2)` on both tables first to check for overlapping column names.

**Trigger warning:** This bug is silent — no error, no warning, no missing column. The dict just has the wrong value. It only shows up as a logic bug when the downstream code reads the field and gets NULL/empty instead of the expected value.

## Database Updates

On every interaction:
1. Update `conversations.stage` if changed
2. Insert into `messages` table
3. Update `leads.last_contact_at`
4. If stage changed, update `funnel_stats`

### Manual Outbound Recording

When Cedric replies on LinkedIn directly (not via the system), the reply monitor detects `is_sender == 1` messages that don't match any system-sent text. These get recorded via `record_manual_outbound()`:

```python
record_manual_outbound(conversation_id, text, timestamp)
```

This function:
- Inserts a row in `messages` with `direction='outbound'`, `status='sent'`, and `draft_text=sent_text=text`
- Sets `stage` to the conversation's current stage (via subquery)
- Sets `sent_at` to the provided timestamp or `utcnow()`

The matching function to detect manual outbounds:

```python
get_recent_sent_outbounds(conversation_id, limit=20)
```

Returns the last `limit` sent outbound messages for a conversation, used to compare against Unipile's chat message list.

### Thread Context: Manual Reply Handling

The `thread_context` JSON array (stored in `conversations.thread_context`) includes entries from ALL outbound sources, tagged by `source`:

```json
[
  {"role": "inbound", "text": "Thanks for reaching out!", "timestamp": "..."},
  {"role": "outbound", "text": "My pleasure, what caught your eye?", "source": "system", "timestamp": "..."},
  {"role": "outbound", "text": "Hey just saw your reply — happy to chat", "source": "manual", "timestamp": "..."}
]
```

LLM draft generation reads this context for conversation history. Manual outbounds are included so the LLM knows what Cedric already said and doesn't repeat or contradict him.

**Critical dedup pattern — use thread_context, NOT text matching.** When detecting manual outbounds, the reply monitor checks `any(msg.get('source') == 'manual' for msg in thread_context)` to avoid re-recording the same message. Text matching fails because Unipile returns raw text with `\xa0` (non-breaking spaces) that doesn't cleanly compare with stored `sent_text`. The thread_context `source` flag is the authoritative dedup key — once a manual reply is recorded with `source='manual'`, subsequent checks find it immediately regardless of encoding/whitespace issues.

**Dedup must happen BEFORE recording.** The first observation of a manual outbound sets `source='manual'` in thread_context. The second observation (next cron tick) finds the flag and skips. Without this guard, the same manual reply gets re-recorded every 5-10 minutes, polluting the thread_context with duplicates that distort draft generation.

### Funnel Stats Note

`record_manual_outbound` does NOT increment funnel stats counters. It's a thread-context-only operation. Manual outbounds are excluded from reply-rate calculations (they're not replies from leads).

## Pipeline Health Monitoring

### Cross-Linked Inspection Pipeline

Every cron cycle runs a chain of checks that produce CRM-relevant data. The post-action inspection is your operational dashboard — check it before diagnosing stage distribution or draft aging issues.

**Execution chain** (from `linkedin-setter` startup checklist):

```
health_check.py         → 10 system dimensions (DB, services, throttle)
[action script runs]    → e.g., telegram_approval_poller.py
post_action_inspection  → Stage distribution, draft status, aging
check_draft_quality     → Content scan on pending drafts (see `linkedin-outreach`)
```

**Where the data lives:**
- Startup checklist & health check → `linkedin-setter` (> startup checklist)
- Draft quality scanning → `linkedin-outreach` (> Draft Quality)
- Funnel math & weekly benchmarks → `linkedin-reporting` (> Funnel Math)

### Diagnostic Patterns from the Post-Action Inspection

**1. Stage Distribution (the Iceberg)**

```
  Stage 0: 156 conversations
  Stage 1: 5 conversations
  Stage 2+: 0 conversations
```

A healthy pipeline is heavily weighted to stage 0 (pending connect). Concern flags:
- **Massive Iceberg** — stage 0 > 95% of total. Normal in early build; concerning if sustained >2 weeks. Cross-reference `linkedin-prospecting` for acceptance-detector health.
- **No Stage 1+** — zero active conversations. Check acceptance detector logs and stale draft state.
- **Stage 2+ stuck** — 3+ conversations at stage 2+ with no movement >7 days. Diagnose/qualify flow blocked.
- **Stage 1 false positives** — leads at stage 1 who are actually SECOND_DEGREE when verified via `/users/{public_id}`. Root cause: acceptance detector promoted based on `/users/relations` hit without FIRST_DEGREE check. Action: batch-verify all stage 1 leads via the profile endpoint, revert false positives to stage 0, reject their pending drafts. Append `(reverted: false positive — was SECOND_DEGREE)` to conversation notes.

**2. Notified Drafts (the Approval Gate)**

```
  Draft #50 | Ivan La Rosa (Stage 1, Open) | age: 7.1h
    hey Ivan, saw you on Jeb Blount's post about ... sa?
```

Notified drafts block the pipeline until approved:
- **Age < 4h** — normal. Cedric hasn't acted yet.
- **Age 4-24h** — needs attention.
- **Age 24-72h** — stale. Re-notification logic in `linkedin-outreach` (> Stale Draft Timeout).
- **Age 7d+** — auto-park. System rejects and parks the lead.

**3. Message Status Distribution**

```
  sent: 43
  notified: 2
```

- `sent` — delivered via Unipile. Track against daily cap (35/day).
- `notified` — pending Cedric's approval on Telegram.
- `draft` — queued but not yet pushed. Next cron tick should deliver.
- `approved` should be zero by end of run — approved messages are sent immediately in the same cycle.

**Pitfall: `queue_drafts_for_approval()` doesn't set `notified_at`.** The function in `approval_gate.py` updates `status = 'notified'` without stamping `notified_at = datetime('now')`. This produces rows with `status='notified'` but `notified_at=NULL`, which:
- Breaks age-based diagnostics — the stale-draft checker can't age them because the timestamp is missing
- Makes the post-action inspection show `age: ?` for every notified draft (see `linkedin-setter` step 7 pitfall)
- Disables auto-park logic (7d threshold can't fire without a timestamp)

**Fix:** The UPDATE in `queue_drafts_for_approval()` must include `notified_at = datetime('now')`:
```python
c.execute(
    "UPDATE messages SET status = 'notified', notified_at = ? WHERE id = ?",
    (datetime.utcnow().isoformat(), draft['id'])
)
```

### Blockage Detection Table

| Pattern | Signal | Action |
|---------|--------|--------|
| Stage 1 grows, stage 2 stays at 0 | No one replies to openers | Kill opener variant, test new one |
| Stage 1 flat for 3+ days, reply monitor returns "0 replies" | No new drafts generated, no inbound messages recorded | Check reply monitor matching: are `chat.attendee_provider_id` values mapping to leads? Unipile `attendees[]` is always empty — check the member_id lookup. Also check `is_sender` field on message objects — absent `sender` field was a real bug |
| Stage 0 unchanged for 5+ days | No new connection requests | Check throttle state, connection sender cron |
| Notified >3 with age >24h | Telegram gate blocked | Re-notify with stale flag |
| Notified >5 with age >72h | System deadlock | Escalate; auto-park after 7d |

### Profile-Specific Metrics

Compare against baselines in `linkedin-setter` > `references/health-check-baselines.md`:
```
Total leads:     <n>
Stage 0:         <n>  (pending connect)
Stage 1+:        <n>  (active conversations)
Sends today:     <n>  (against cap of 35)
Throttle left:   <n>  (< 5 = warning)
```

## Account Takedown Recovery

When a LinkedIn account linked via Unipile goes down (status = `CREDENTIALS`):

1. **Verify via API:** `GET /accounts` — check each account's `sources[0].status`. `OK` = live, `CREDENTIALS` = dead.
2. **Park orphaned conversations:** All conversations bound to the dead account must be set to `status = 'parked'` so they stop appearing in active pipeline counts:
   ```sql
   UPDATE conversations SET status = 'parked', updated_at = ?
   WHERE account_id = '<dead_account_id>' AND status = 'active'
   ```
3. **Reject pending drafts:** Any `draft` or `notified` messages tied to dead-account conversations get rejected:
   ```sql
   UPDATE messages SET status = 'rejected'
   WHERE conversation_id IN (SELECT id FROM conversations WHERE account_id = '<dead_account_id>')
   AND status IN ('draft', 'notified')
   ```
4. **Remove from throttle LIMITS:** Edit `shared_throttle.py` — remove the dead account from `LIMITS` dict, adjust `TOTAL_PER_DAY` down.
5. **Remove from acceptance detector ACCOUNTS:** Edit `run_acceptance_detector.py` — remove dead account from `ACCOUNTS` dict.
6. **Purge throttle state file:** Remove the dead account's key from `.linkedin-throttle.json` so old sends don't count against the new single-account budget.
7. **Update .env:** Remove any `_BACKUP` or secondary account env vars.
8. **Audit all scripts** for hardcoded references to the dead account ID.

**Why step 6 matters:** The throttle state file accumulates per-account send counts. If you remove the account from LIMITS but not from the state file, the dead account's old sends still count in global totals (if queried by ID) and the state file grows stale data.

## Search Before Create

Before adding any new lead:
1. Search DB by linkedin_url
2. Search DB by name + company
3. If exists, update existing record (don't duplicate)
4. If new, create with stage=0
