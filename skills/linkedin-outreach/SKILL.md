---
name: linkedin-outreach
description: "Message drafting, stage advancement, and sequence design for LinkedIn DM Setter."
version: 2.2.0
platform: linux
metadata:
  hermes:
    tags: [linkedin, outreach, messaging, sequences]
---

# LinkedIn Outreach

## Message Drafting Rules

1. One message = one question maximum
2. Lowercase-casual, no emojis, short sentences
3. No pitch until prospect names a problem (Stage 3 exit)
4. Compliments must be specific and true
5. Never ask what's already on their profile
6. No fabrication of results or connections

## Stage-1 Openers: Cedric's Exact Format (Updated June 11)

**NEVER generate a different format.** Cedric explicitly rejected the old "hey name, your take on X was sharp — what's your biggest Y?" structure and the interim "write like you're texting a peer" experiment. The ONLY acceptable format is:

### The Formula
```
hey {first_name}, noticed {specific topic from the post they engaged with}.
we built free buying signals delivered daily to your mailbox,
{mind if i send you the link? / happy to drop the link if you want / want me to send it over?}
```

### Exact Constraints
- **Always starts with** `hey {first_name},` — lowercase `hey`, lowercase name (use `.lower()` post-processing to enforce)
- **Topic reference must be contextual** to the post they engaged with. If the hook says "Vanesa's post about sdr teams doing outreach backwards", say `"noticed vanesa's post about sdr teams doing outreach backwards"` — NOT `"noticed your interest in sdr"`. Pull the actual topic from the hook context. 3-6 words. Be specific, not generic.
- **The offer is ALWAYS about buying signals.** Never AI tools, workflows, lead research, or client acquisition. Use: `"free buying signals delivered daily to your mailbox"` / `"free buying signals for your outbound stack"` / similar.
- **End with a low-pressure ask:** `"mind if i send you the link?"` / `"happy to drop the link if you want"` / `"want me to send it over?"` — vary the phrasing slightly across messages.
- **All lowercase.** No emojis. No em dashes. No periods after `hey {first_name},`.
- **Max 3 sentences.** Shorter is better.
- **Sound like you typed it on a phone.** Direct, slightly rough, no fluff, no polish.

### Audience
The targets are **GTM engineers and growth operators** — technical builders who run outbound systems. Not traditional salespeople. They care about efficiency, automation, signals, and stack consolidation. Every message should feel like a peer sharing something useful, not a salesperson pitching.

### LLM Prompt (in `_generate_opener_with_llm()`)
The prompt in `generate_draft.py` has a format example and explicit rules. Key elements:
```python
f"FORMAT (follow this exactly):\n"
f"\"hey {first_name}, noticed your interest in [topic] on a post. "
f"we built free signals, delivered directly to your mailbox daily, "
f"mind if i send you the link?\"\n"
```
The output MUST be run through `.lower()` to enforce uniform casing.

### Common Quality Failures (Anticipate and Avoid)
| Problem | What the LLM does | Fix |
|---------|------------------|-----|
| Generic topic ref | says "noticed your interest in claude" when hook says "Vanesa's post about sdr teams" | Add explicit rule: use the actual topic from context, not a broad category |
| Name not lowercase | "hey Asim" instead of "hey asim" | Post-process with `.lower()` |
| Offer drifts from buying signals | offers "ai workflow", "client acquisition", etc. | Tight rule: ALWAYS buying signals |
| Reference explains where you found them | "saw your comment on..." or "caught you on..." | The formula already handles this — just "noticed {topic}" |
| Multiple questions | "have you tried X? let me know?" | One low-pressure ask only |

### Topic Extraction from Hooks
The `personalization_hook` field contains values like:
```
saw you on Vanesa Ponce's post about I've Created The Ultimate Claude Resource...
```
The prompt extracts a `short_topic` by stripping the prefix (`saw you on [name]'s post about`) and keeping ~60 chars of the actual post content. This topic text is what the LLM uses to write a contextual reference. If the hook is truncated (mid-word), the topic will be slightly broken — this is accepted as long as the core subject is clear.

### Regeneration Workflow
When the opener format changes and existing drafts need updating:
1. Fetch all pending drafts (`status IN ('notified', 'draft') AND direction='outbound'`)
2. Set old drafts to `status='rejected'`
3. Generate new drafts via `_generate_opener_with_llm()`
4. Queues with `status='notified'` (jumps straight to notified, bypasses draft)
5. Push to Telegram via `send_message()` with the `Draft #N (Name): "..." ➡️ approve N | reject N` format
6. Clean up temporary scripts

### Fallback
When the LLM call fails (no API key in `.env`, network timeout, API error), the function falls back to a template: `f"hey {first_name}, {hook}?"`. This exists for reliability but should never be the production path — if the LLM is consistently unavailable, fix the API key or provider, not the prompt.

## Stage-Specific Templates

### Stage 0: Connection Request
Blank or short note. No pitch.
- Variant A: blank (just connect)
- Variant B: "hey {{first_name}}, saw your work on {{specific_thing}}. would love to connect."

### Stage 1: Open (Opener)
Goal: stop being a stranger. Low-pressure offer share.
**CEDRIC'S FORMAT (MANDATORY — no other format accepted):**
`"hey {first_name}, noticed {specific topic from post}. we built free buying signals delivered daily to your mailbox, {mind if i send you the link?}"`

See `linkedin-outreach` > Stage-1 Openers: Cedric's Exact Format for the full spec, prompt code, constraints, and quality failure table.

### Stage 2: Filter Intent
Goal: score where they are.
Template: "are you more focused on [option_a] or [option_b] right now?"
Example: "are you more focused on scaling outbound right now or tightening what you already have?"

### Stage 3: Diagnose
Goal: let THEM name the problem.
Template: "[validate their win] -> [ask about current state] -> [surface gap with question]"
Example: "nice, sounds like you've got the volume going. how's the reply rate holding up with all those tools running?"

### Stage 4: Frame
Goal: move from problem-aware to solution-aware.
Template: "that's a common pattern when [their situation]. ever thought about [area ACA fixes]?"
Example: "that's a common pattern when you're running 4+ tools for one pipeline. ever thought about consolidating the whole stack?"

### Stage 5: Qualify
Goal: confirm fit + active interest.
Template: "if there was a way to [outcome], would that be worth a conversation?"
Example: "if there was a way to get all that done in one system and cut the tool cost by 80%, would that be worth a conversation?"

### Stage 6: Earn the Right (Proof)
Goal: show this is solvable.
Template: "[one proof point from §4]. [soft CTA to call]"
Example: "we had a 3-person agency doing $15K/mo go from 1-2 calls/week to 11 booked calls in their first 2 weeks. worth a quick look?"

### Stage 7: Book
Goal: lock the call.
Template: "i've got [time_a] or [time_b] this week. which works better?"
After agreement: get email, send calendar invite.

### Stage 8: Nurture
Goal: protect show-up rate.
- Share relevant resource (blog post, case study)
- ~24h before call: short excited reminder
- If no-show: one reschedule attempt, then park

## Pre-Send Safety: 1st-Degree Verification

**A-class gate:** Only drafts for `icp_score >= 9` leads reach Telegram for approval. All other drafts are auto-rejected at the acceptance detector stage — generated for thread history, then immediately set to `status='rejected'`. Cedric never sees them. This is Cedric's explicit direction (June 9, 2026): "If these are not A class leads, I don't give a fuck."

### Three-Layer Enforcement

1. **Discovery import** (`discover_posts.py`): Only saves score 9+ leads to DB.
2. **Pending drafts query** (`db_schema.get_pending_drafts()`): SQL filter `AND l.icp_score >= 9`.
3. **Acceptance detector** (`run_acceptance_detector.py`): After draft generation, checks score. If < 9, immediately sets to `status='rejected'` silently.

```python
lead_data = get_lead_by_id(lead_id=lead['id'])
icp_score = (lead_data or {}).get('icp_score', 0) or 0
if icp_score >= 9:
    drafts += 1  # let it flow to Telegram
else:
    c.execute("UPDATE messages SET status = 'rejected' WHERE id = ?", (msg_id,))
```

Before any DM leaves via Unipile, verify the lead is actually connected at send time. Stage numbers alone are unreliable (pre-existing connections, detector drift, manual DB edits).

**Method:** Query `/users/{public_id}` and check `network_distance == 'FIRST_DEGREE'`.
- Returns `FIRST_DEGREE`: proceed to send.
- Returns `SECOND_DEGREE` or any other value: block the send, log, requeue for next detector run.
- API error (e.g., 422): treat as not connected -- block.

**Why not `/users/relations`?** That endpoint returns all connections, sorted by `added_recent` (which returns OLDEST first, not newest). For accounts with 1000+ connections, checking membership requires pagination. The profile lookup is one call, definitive.

### Apply This Check at Acceptance Detection Time Too

The `/users/relations` endpoint is also unreliable for the acceptance detector's promotion path. A lead can appear in the relations list while still being SECOND_DEGREE (pending invite, cached state, cross-account overlap). The stage-0→1 promotion in `run_acceptance_detector.py` MUST verify `network_distance == 'FIRST_DEGREE'` before calling `advance_stage()`.

**Same method, same endpoint, earlier in the flow.** Don't wait until send time to catch a false positive — by then a draft has already been generated and pushed to Telegram for approval. Catch it at promotion time and the draft never exists.

See `linkedin-crm` (> Stage Management Rules > Rule 7) for the enforcement approach.

## Stage-0 Hard Guard: Never Draft for Unconnected Leads

**CRITICAL:** A lead at `stage=0` has not accepted the connection request. Drafting or queuing a message for them is a bug that will anger Cedric.

**Enforce at two layers:**

1. **Draft generation layer** (`generate_draft()`):
```python
conv = get_conversation(lead_id)
if conv['stage'] == 0:
    raise ValueError(f"Cannot generate draft for {lead['full_name']}: stage 0 -- not yet connected")
```

2. **DB insert layer** (`queue_draft()`):
```python
c.execute('SELECT stage FROM conversations WHERE id = ?', (conversation_id,))
row = c.fetchone()
if row['stage'] == 0:
    raise ValueError('Cannot queue draft for stage-0 conversation -- not yet connected')
```

**Why two layers?** The generator layer catches logic errors. The DB layer catches race conditions and direct callers that bypass the generator.

## Reply Monitor: Unipile Chat Matching Quirk

The `reply_monitor.py` script polls Unipile for inbound messages and advances conversation stages. It has a critical matching gotcha.

**The bug:** The code checks `chat.get('attendees', [])` and tries to match `attendees[].public_identifier` against leads. But Unipile ALWAYS returns `attendees: []` (empty array) for LinkedIn chats.

**The correct field is `chat.attendee_provider_id`** (top-level, not inside `attendees[]`). This contains a LinkedIn internal `member_id` like `ACoAAAun5dUBjFK1EQVc4wfXRG660X_VuY__irg`. To match it against a lead, you need to:

1. Fetch all connections via `GET /users/relations` (which returns `member_id` + `public_identifier`)
2. Build a dict: `member_id -> lead` lookup
3. Match `chat.attendee_provider_id` against this dict

**Implementation pattern (added 2026-06-08):**

```python
def fetch_connection_member_ids(api, account_ids):
    member_to_lead = {}
    lead_by_pid = {}
    
    for lead in get_all_active_leads():
        public_id = extract_public_id(lead['linkedin_url'])
        if public_id:
            lead_by_pid[public_id] = lead
    
    for account_id in account_ids:
        res = api.request('GET', '/users/relations', {
            'account_id': account_id,
        })
        if res.get('status') == 200:
            for rel in res['data'].get('items', []):
                member_id = rel.get('member_id', '')
                public_id = rel.get('public_identifier', '')
                if member_id and public_id in lead_by_pid:
                    member_to_lead[member_id] = lead_by_pid[public_id]
    
    return member_to_lead, lead_by_pid
```

Then in the chat loop, try TWO matching methods:

```python
# Method 1: Check attendees array (old path — rarely populated)
for att in attendees:
    att_id = att.get('public_identifier') or att.get('provider_id', '')
    if att_id in lead_lookup:
        matched_lead = lead_lookup[att_id]
        break

# Method 2: Match by attendee_provider_id against member_id from connections
if not matched_lead and att_provider:
    if att_provider in member_to_lead:
        matched_lead = member_to_lead[att_provider]
```

**Why Method 1 still exists:** Some Unipile account types (not LinkedIn) do populate `attendees[]`. Keeping both methods maintains backward compatibility if Unipile changes their API.

**Testing the fix:** Run `run_reply_monitor.py` and check output for "Reply from <name>" lines. Before the fix, it returns "Replies: 0" even when leads have replied. After the fix, it finds them.

**Pitfall: The `/users/relations` endpoint returns connections sorted by oldest-added first.** For accounts with 1000+ connections, pagination may be needed. By default, we fetch the first page (19 connections for a newish FR account). If a connection was recently accepted but not in the first page, the member_id lookup misses it. Increase the `limit` parameter if needed.

### Manual Outbound Detection: When Cedric Replies on LinkedIn

**The gap:** The reply monitor originally skipped ALL `is_sender == 1` messages (anything from our account). When Cedric manually replied on LinkedIn (not via the system), those messages were invisible — no thread context update, no follow-up timer reset. The system thought nothing happened and would generate auto-follow-ups on top of his manual replies.

**The fix (2026-06-08):** The reply monitor now processes `is_sender == 1` messages too. Not all of them — only the ones that don't match a system-sent message. The algorithm:

1. Fetch recent sent outbounds for the conversation via `get_recent_sent_outbounds(conv_id, limit=20)`
2. For each `is_sender == 1` message, check if its text matches any known system-sent message (strip-compare)
3. If no match found → it's a manual reply from Cedric
4. Record via `record_manual_outbound()` with a `[manually replied by Cedric]` tag in `draft_text` (so future queries can distinguish it)
5. Update thread context with `{'role': 'outbound', 'text': msg_text, 'source': 'manual'}`
6. Update `last_contact_at` to reset the follow-up timer
7. Do NOT generate a draft or advance stage — the ball is in the lead's court now

**Why text matching was not reliable enough?** Initial implementation tried text matching for dedup (`sent_text.strip() == msg_text.strip()`), but Unipile returns `\xa0` (non-breaking space) characters that SQLite stores differently. Exact comparison failed silently, causing the same manual reply to be re-recorded every cron run.

**The production dedup is thread_context-based:**

```python
if is_sender == 1:
    recent_sent = get_recent_sent_outbounds(matched_lead['conv_id'], limit=20)
    was_system_sent = any(
        s['sent_text'] and s['sent_text'].strip() == msg_text.strip()
        for s in recent_sent
    )
    if not was_system_sent:
        # Dedup by thread_context — avoids \xa0 encoding mismatch
        context = json.loads(matched_lead.get('thread_context') or '[]')
        already_manual = any(m.get('source') == 'manual' for m in context)
        if not already_manual:
            record_manual_outbound(matched_lead['conv_id'], msg_text, msg_timestamp)
            update_lead(matched_lead['id'], last_contact_at=...)
            context.append({'role': 'outbound', 'text': msg_text, 'source': 'manual'})
            update_thread_context(matched_lead['conv_id'], context[-10:])
```

No text comparison for dedup — just check if `source: 'manual'` already exists in the thread context. This is the only reliable approach.

**New db_schema.py helpers:**

```python
def record_manual_outbound(conversation_id, text, timestamp=None):
    """Record a manual outbound message sent by Cedric on LinkedIn (not via system).
    Does NOT generate a draft or advance stage — just records for thread context.
    """
    conn = get_conn()
    c = conn.cursor()
    c.execute('''
    INSERT INTO messages (conversation_id, direction, stage, draft_text, sent_text, status, sent_at)
    VALUES (?, 'outbound', (SELECT stage FROM conversations WHERE id = ?), ?, ?, 'sent', ?)
    ''', (conversation_id, conversation_id, text, text, timestamp or datetime.utcnow().isoformat()))
    msg_id = c.lastrowid
    conn.commit()
    conn.close()
    return msg_id


def get_recent_sent_outbounds(conversation_id, limit=5):
    """Get recent sent outbound texts for a conversation to match against Unipile."""
    conn = get_conn()
    c = conn.cursor()
    c.execute('''
    SELECT sent_text, sent_at FROM messages
    WHERE conversation_id = ? AND direction = 'outbound' AND status = 'sent'
    ORDER BY sent_at DESC LIMIT ?
    ''', (conversation_id, limit))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows
```

**Why the `[manually replied by Cedric]` tag?** So queries against the `messages` table can distinguish system-sent from manual outbounds without joining on conversation_id/sent_text. Used in pipeline inspection and for counting manual vs automated volume.

**Pitfall: is_sender field from Unipile can be absent (None).** The `msg.get('is_sender')` returns `None` if the field doesn't exist. Compare explicitly to `1` — NOT truthiness — because `is_sender: 0` is falsy but NOT absent. Always use `if is_sender == 1:`.

**Pitfall: scope shadowing.** The per-chat counter `manual_outbounds_found = 0` was placed inside the chat loop, shadowing the function-level variable. The outer counter always stayed 0. Fix: declare only at function scope and increment directly.

**Pitfall: `\xa0` (non-breaking space) encoding mismatch between Unipile and SQLite.** LinkedIn messages frequently contain `\xa0` characters used by LinkedIn's WYSIWYG editor for spacing. Unipile returns these literally in the JSON response. When stored in SQLite and retrieved for comparison via `strip()`, the encoding doesn't match — `"word1\xa0word2".strip() == "word1 word2".strip()` is `False` even though visually identical. This breaks any dedup based on `sent_text` comparison. Thread_context-based dedup avoids this entirely because it checks `source: 'manual'` in the JSON — no text involved.

### Pitfall: `is_sender` vs `sender == 'self'` — Wrong Field Name Silences All Inbound Detection

**The bug:** The reply monitor checked `msg.get('sender') == 'self'` to distinguish our messages from the lead's replies. But Unipile's Message API does NOT have a `sender` field. It uses `is_sender` (integer: 0 = from the other person, 1 = from us).

Because `msg.get('sender')` always returns `None` (field doesn't exist), the check `None == 'self'` is always `False`, so EVERY message passed through — including our own openers. The reply monitor stored our "hey {name}, saw you on..." text as an "inbound reply" from the lead, then generated a follow-up draft responding to our own message.

**Symptom:** The database shows multiple inbound messages per conversation with text matching known outbound openers. The reply monitor reports "N replies found" but the texts are our own messages. Generated drafts don't make sense (responding to our own opener).

**The correct field:** Messages from the Unipile chats/{chat_id}/messages endpoint have this structure:

```json
{
  "text": "Thanks for reaching out!",
  "is_sender": 0,          // ← 0 = from lead, 1 = from us
  "sender_id": "ACo...",   // ← internal LinkedIn member_id
  "account_id": "ULq...",
  "timestamp": "..."
}
```

**Fix — check `is_sender` instead:**

```python
for msg in messages:
    # is_sender: 0 = from the lead, 1 = from us
    if msg.get('is_sender') == 1:
        continue  # Skip our own messages
    # This is an inbound reply from the lead
    msg_text = msg.get('text', '')
    ...
```

**Why `get('is_sender') == 1` and not `get('is_sender')`:** The field is an integer 0/1, not a boolean. `is_sender: 0` is falsy but NOT `None` — `if msg.get('is_sender'):` would incorrectly skip leads' messages because `0` is falsy. Always compare explicitly to `1`.

**Verification after fix:** Run the reply monitor and confirm the output matches only REAL inbound messages:
```bash
cd ~/.hermes/profiles/linkedin-setter && python3 scripts/run_reply_monitor.py
# Expected: "Replies: N | Stages advanced: ..."
# Scroll down to any "Reply from <name>" lines — the text should be the lead's words,
# not our opener text.
```

**One-time data cleanup after fixing this bug:** Delete any messages in the DB with `direction='inbound'` that are actually our own opener text. These can be identified by:
- Text starting with "hey", "hi", "quick one" — our opener patterns
- Text matching known outbound messages in the same conversation
- Generated drafts (with `status='draft'` or `status='notified'`) that respond to our own opener — these should be rejected

```sql
-- Identify bogus inbound messages
SELECT m.id, l.full_name, m.draft_text
FROM messages m
JOIN conversations c ON m.conversation_id = c.id
JOIN leads l ON c.lead_id = l.id
WHERE m.direction = 'inbound'
AND (m.draft_text LIKE 'hey %' OR m.draft_text LIKE 'hi %');

-- Delete them (after confirming they're bogus)
-- DELETE FROM messages WHERE id IN (...);
```

**Reference:** Unipile chat object structure:
```json
{
  "id": "chat_id",
  "attendees": [],                // ← ALWAYS EMPTY for LinkedIn
  "attendee_provider_id": "ACo...", // ← THE ACTUAL ID FIELD
  "provider_id": "2-YzRj...",      // ← Unipile internal ID, not LinkedIn's
  "account_id": "ULq...",
  "timestamp": "2026-06-08T03:52:22.000Z"
}
```

## Troubleshooting: Silent Import Failures from `generate_draft.py`

**Symptom:** Multiple cron jobs erroring simultaneously — acceptance detector, reply monitor, approval gate. All import from `generate_draft.py`.

**Root cause:** A corrupted `generate_draft.py` file (missing `fills = {` line, stray characters, duplicate lines) causes a `SyntaxError` at import time. Every script that does `from generate_draft import generate_draft` fails immediately, not at the calling line.

**Diagnosis:**
```bash
python3 -c "import py_compile; py_compile.compile('generate_draft.py', doraise=True)"
```
If this fails, the importing scripts are fine — the dependency is broken. Don't waste time debugging them.

**Fix:** Read `generate_draft.py` looking for:
- Missing dict assignments like `fills = {` (key-value pairs hanging outside any dict)
- Duplicate `raise` lines (copy-paste artifacts)
- Stray closing braces `}` without matching opening braces

## Hook Truncation Sanitization

LinkedIn's API returns truncated post text. Hooks built from `discover_posts.py` as `"saw you on <name>'s post about <post_text>"` carry API-side truncation (mid-word cutoffs like "Opu" instead of "Opus", "audien" instead of "audience").

**Prevention in `generate_draft.py`:**
Always run `clean_hook()` on the personalization_hook before filling templates:

```python
def clean_hook(raw_hook):
    if not raw_hook:
        return 'your recent work'
    import re, os
    text = raw_hook.replace('\n', ' ').strip()
    # Ellipsis check before early return (.... ends with dot, not sentence end)
    has_ellipsis = re.search(r'[.\N{HORIZONTAL ELLIPSIS}]{3,}\s*$', text)
    if len(text) < 30 or (text[-1] in '.!?' and not has_ellipsis):
        return text
    words = text.split()
    if not words:
        return 'your recent work'
    # Remove ellipsis + preceding word
    if has_ellipsis:
        text = re.sub(r'\s*[.…]{3,}\s*$', '', text)
        words = text.split()
        if len(words) > 1:
            text = ' '.join(words[:-1])
        elif len(words) == 1 and len(words[0]) < 15:
            return 'your recent work'
        if text and text[-1] in '.!?':
            return text
        words = text.split()
    # Remove trailing word fragments (< 4 chars, no end punct)
    while words and len(words) > 1:
        last = words[-1]
        clean = last.rstrip('.,!?;:\'"')
        if len(clean) <= 3 and last[-1] not in '.!?':
            words = words[:-1]
        else:
            break
    if not words:
        return 'your recent work'
    text = ' '.join(words)

    # Dictionary check for 4-6 char trailing words without punctuation
    # Catches truncations like "leade" (should be "leader"), "audien" ("audience")
    # that are too long for the < 4 char check but still clearly fragments.
    # Uses /usr/share/dict/american-english-small (51K words, installed via
    # apt-get install wamerican-small). Lazy-loaded once per session.
    words = text.split()
    if len(words) > 2:
        last = words[-1]
        clean = last.rstrip(".,!?;:'\"")
        if 4 <= len(clean) <= 6 and last[-1] not in '.!?':
            dict_path = '/usr/share/dict/american-english-small'
            if os.path.exists(dict_path):
                try:
                    with open(dict_path) as f:
                        if not hasattr(clean_hook, '_dict_words'):
                            clean_hook._dict_words = {
                                line.strip().lower() for line in f if line.strip()
                            }
                        word_set = clean_hook._dict_words
                except Exception:
                    word_set = set()
                if clean.lower() not in word_set:
                    words = words[:-1]
                    text = ' '.join(words) if words else 'your recent work'

    # Fallback if too short or meaningless
    if len(text) < 15:
        return 'your recent work'
    words = text.split()
    if len(words) <= 3:
        return 'your recent work'
    return text
```

Wire into fills dict:
```python
'hook': clean_hook(lead.get('personalization_hook') or ''),
```

## Template Fill Completeness — Pitfall

The `fills` dict in `generate_draft()` MUST contain every `{placeholder}` used in templates, or the `KeyError` handler will silently leave the placeholder in the final text.

**Observed failure (2026-06-08):** Stage-1 templates use `{first_name}` but fills dict was missing `first_name`. Result: `"hey {first_name}, saw you on..."` sent verbatim to Telegram.

**Fix:** Every template variable must appear in fills:
```python
fills = {
    'first_name': lead.get('first_name') or 'there',
    'hook': clean_hook(...),
    # ... all other fill keys
}
```

**Verification:** After adding a new fill key, run:
```python
import re
# Extract all {placeholders} from templates
placeholders = set()
for stage_data in STAGE_TEMPLATES.values():
    for variant in stage_data['variants'].values():
        placeholders.update(re.findall(r'\{(\w+)\}', variant))
# Compare against fills dict keys
missing = placeholders - set(fills.keys())
if missing:
    raise ValueError(f'Missing fill keys: {missing}')
```

## Telegram Notification Deduplication

The approval gate cron runs every 5 minutes. If `get_pending_drafts()` only filters by `status='draft'`, the same drafts get pushed to Telegram on every cron tick. Cedric sees the same draft 12 times per hour.

**Pattern: `notified` status transition**

1. When a draft is first pushed to Telegram, change its status from `draft` to `notified`:
```python
if send_telegram(text):
    c.execute("UPDATE messages SET status = 'notified' WHERE id = ?", (draft['id'],))
```

2. `get_pending_drafts()` queries `status IN ('draft', 'notified')` so approved/sent/rejected items are excluded.

3. On subsequent cron runs, skip already-notified drafts:
```python
for draft in drafts:
    if draft.get('status') == 'notified':
        continue  # Already sent to Telegram
    # ... send and mark as notified
```

**Why not just query `status='draft'`?** Because `approve_message()` changes status to `approved`, and we still want to show `notified` items in the pending list for Cedric reference. The `notified` state means "Cedric has seen this, awaiting his action."

## Stale Draft Timeout and Re-Notification

> ⚠️ **REALITY GAP:** The tiered re-notification logic below (24h nudge, 72h burst, 7d auto-reject) is documented but NOT yet implemented in `approval_gate.py`. The current script simply skips `notified` drafts with a `continue` and never checks `notified_at`. This means drafts can sit forever with no reminder to Cedric. The code below is the target implementation — wire it into `approval_gate.py`'s `queue_drafts_for_approval()` as a second pass after the dedup loop.

Drafts can sit in `notified` status indefinitely if Cedric misses the Telegram notification or is busy. The funnel blocks entirely: no openers sent -> no replies -> no bookings. This is a system-level risk, not user-avoidable.

**Problem: deadlock at the Telegram gate.** After 24+ hours in `notified` status with no approve/reject action, the system keeps running but makes zero progress. Every cron tick reports "0 new drafts" because dedup suppresses re-sends, but the same drafts sit frozen.

**Solution: tiered re-notification with stale-draft timer.**

Track `notified_at` timestamp on each draft. Re-notify Cedric based on elapsed time:

| Elapsed Since Notified | Action |
|----------------------|--------|
| < 24 hours | No action — regular dedup |
| 24-72 hours | Re-send to Telegram as a gentle nudge: append "(⚠️ stale — Xd old)" to the draft message |
| 72 hours+ | Escalate to weekly-report; tag as "⛔ STALE DRAFT — 3+ days old". Send burst summary of all stale drafts together |
| 7 days+ | Auto-reject with reason `stale_timeout`, park lead. Inform Cedric via Telegram |

**Implementation in approval_gate.py:**

1. Add `notified_at` column to `messages` table:
```sql
ALTER TABLE messages ADD COLUMN notified_at TEXT;
```
Set once when status transitions `draft` -> `notified`:
```python
c.execute(
    "UPDATE messages SET status = 'notified', notified_at = ? WHERE id = ?",
    (datetime.utcnow().isoformat(), draft['id'])
)
```

2. Second pass after dedup skip: scan already-notified drafts, compute age, re-notify if stale:
```python
from datetime import datetime, timedelta, timezone

for draft in drafts:
    if draft.get('status') == 'notified':
        notified_at_str = draft.get('notified_at')
        if not notified_at_str:
            continue
        notified_at = datetime.fromisoformat(notified_at_str)
        if notified_at.tzinfo is None:
            notified_at = notified_at.replace(tzinfo=timezone.utc)
        age_hours = (datetime.now(timezone.utc) - notified_at).total_seconds() / 3600
        if age_hours < 24:
            continue
        flag = "(⚠️ stale — " + str(int(age_hours / 24)) + "d old)"
        if age_hours >= 72:
            flag = "⛔ STALE — " + str(int(age_hours / 24)) + "d old"
        if age_hours >= 168:
            auto_reject_draft(draft['id'])
            continue
        text = format_draft_for_approval(draft) + " " + flag
        if send_telegram(text):
            c.execute(
                "UPDATE messages SET notified_at = ? WHERE id = ?",
                (datetime.utcnow().isoformat(), draft['id'])
            )
```

3. `auto_reject_draft()`:
```python
def auto_reject_draft(msg_id):
    c.execute("UPDATE messages SET status = 'rejected' WHERE id = ?", (msg_id,))
    c.execute("""
        UPDATE conversations SET status = 'parked', notes = ?
        WHERE id = (SELECT conversation_id FROM messages WHERE id = ?)
    """, ('auto-parked: draft stale 7d+', msg_id))
```

**Why 7d auto-reject?** A lead waiting 7+ days for the first message after accepting a connection request has likely forgotten why they connected. Sending cold after that delay damages Cedric's brand more than not sending. Auto-reject preserves the relationship; the lead can be approached in a future campaign.

**Pitfall: `notified_at` column may not exist yet.** Handle idempotently:
```python
try:
    c.execute("ALTER TABLE messages ADD COLUMN notified_at TEXT")
except:
    pass  # Column already exists
```

**Pitfall: `notified_at` backfill for existing notified drafts.** When the `notified_at` column is first added (migration) or when drafts were set to `notified` status before the column existed (race condition between cron runs), existing notified drafts will have `notified_at IS NULL`. The stale-draft timer skips NULL timestamps (the `if not notified_at_str: continue` line), so those drafts are invisible to the re-notification logic.

**Fix:** Run a one-time backfill from `created_at` after migration:
```python
c.execute("""
    UPDATE messages SET notified_at = created_at
    WHERE status = 'notified' AND notified_at IS NULL
""")
conn.commit()
```
This approximates the notification time. More accurate would be to track when Telegram was actually called, but created_at is a safe lower bound (the draft was definitely created by that time).

**Pitfall: acceptance detector bypasses the `draft`→`notified` transition entirely.** The stale-draft timer pattern above (stamping `notified_at` when transitioning `draft`→`notified`) only covers the approval gate path. The acceptance detector (`run_acceptance_detector.py`) creates drafts directly with `status='notified'` — it never passes through the `draft` state. This means `notified_at` is never stamped, even if the column exists and the migration ran successfully. Post-action inspection then shows `age: ?` for every draft from this path. **To fix:** add `notified_at = datetime.utcnow().isoformat()` to the acceptance detector's draft-insert query alongside the `status='notified'` assignment.

## Approval: One-by-One vs Batch

**Cedric prefers individual Telegram notifications.** Do NOT send a batch summary like "3 drafts awaiting approval." Send each draft as its own message so he can review and act on it immediately.

### Batch (avoid):
```
3 drafts awaiting approval:
- Eric: "hey eric, saw your comment on..."
- Maria: "quick one, maria..."
```

### One-by-one (use):
```
Draft #27 (Eric Jonathan Willis, stage 1):
"hey eric, saw your comment on Vanesa's post about..."
➡️ reply: approve 27 | reject 27 | edit [27] <new text>
```

This also enables immediate Telegram action replies (`approve 27`) without parsing a list.

### Approval Card Format (Live)

The `format_draft_for_approval()` function in `approval_gate.py` builds a structured card for each draft. The card includes:

**Fields (in order):**
- `Draft #<id>` — unique message ID
- `Lead:` — full name
- `Title:` — LinkedIn headline
- `Company:` — company name
- `Stage:` — conversation stage + connected status
- `Sender:` — account name resolved via `shared_throttle.LIMITS[account_id].name` (e.g. "Cedric (FR)")

**Their last reply** (fetched via `get_recent_inbound()`):
- If the conversation has inbound `received` messages, the last 1-2 are shown with `[timestamp]` prefix
- Queried by `conversation_id`, ordered by `id DESC`, limited to 2, then reversed for chronological display
- Timestamps are trimmed to YYYY-MM-DD HH:MM from the ISO string
- If no inbound messages exist, this section is silently omitted

**Draft:** — the message text in `<i>italics</i>`

**Telegram HTML formatting:** Uses `<b>bold</b>` for labels and `<i>italic</i>` for content. The `send_telegram()` function sends with `parse_mode='HTML'`.

**`get_recent_inbound()` helper:**
```python
def get_recent_inbound(conversation_id, limit=2):
    c.execute('''
        SELECT draft_text, sent_at, created_at FROM messages
        WHERE conversation_id = ? AND direction = 'inbound' AND status = 'received'
        ORDER BY id DESC LIMIT ?
    ''', (conversation_id, limit))
    rows = [dict(r) for r in c.fetchall()]
    return list(reversed(rows))  # oldest first
```

**Sender resolution chain:**
1. `account_id` from draft (via `get_pending_drafts()` using `COALESCE(c.account_id, m.account_id)`)
2. Lookup via `shared_throttle.LIMITS[account_id].name`
3. Fallback: first 12 chars of `account_id`
4. Ultimate fallback: `"unknown"`

When adding a new LinkedIn profile to the system, add it to `shared_throttle.LIMITS` (in `scripts/shared_throttle.py`) with a `name` key so approval cards show the correct sender.

**Approval card example (with context):**
```
<b>Draft #273</b>

<b>Lead:</b> Maria Shrayber
<b>Stage:</b> 3 (CONNECTED)
<b>Sender:</b> Cedric (FR)

<b>Their last reply:</b>
<i>[2026-06-12 11:30] Right now we are focused on intelligence, the outbound still didnt touch</i>
<i>[2026-06-12 12:00] Currently we are not doing outbound for the app im working on...</i>

<b>Draft:</b>
<i>nice. when you look at your current outbound setup, what would you change if you could?</i>
```

**Pitfall — `m.*` column name collision:** The `get_pending_drafts()` query previously used `SELECT m.*, c.account_id`. Since both `messages` and `conversations` tables have an `account_id` column, `m.*` (which includes `m.account_id`) was returned FIRST in the result set, and `sqlite3.Row` keeps the FIRST occurrence of a duplicate column name, not the last. Since old messages have `m.account_id = NULL`, the conversation's `c.account_id` was silently overwritten. The fix was to switch to an explicit column list with `COALESCE(c.account_id, m.account_id) as account_id`. See `linkedin-crm` > Database Query Pitfalls > `m.*` Column Name Collision for the full pattern.

## Backlogged Drafts: Consecutive-Stage Pileup

**Observed pattern (2026-06-12, Paul Kennedy #251+#253):** When a lead replies (even a simple connection-acceptance message like "Hi Cedric - many thanks for your invitation to connect") before the stage 1 opener is approved, the acceptance detector advances the conversation to stage 2 and generates a stage 2 follow-up draft. Meanwhile the stage 1 opener is still sitting in `notified` status. Result: two pending drafts for the same lead at different stages.

**This is normal behavior, not a bug.** The system is working as designed — each stage generates the appropriate message. But the agent processing approvals needs to understand what's happening:

### Diagnosis

When you see multiple drafts for the same lead at different stages:

```sql
SELECT m.id, m.stage, m.status, m.draft_text
FROM messages m
JOIN conversations c ON m.conversation_id = c.id
WHERE c.lead_id = <lead_id>
AND m.status IN ('notified', 'draft')
ORDER BY m.id
```

Key questions:
- Are the messages at **consecutive stages** (stage 1 opener + stage 2 follow-up)?
- Did the lead **actually reply** to advance stages, or is this a false-positive stage advance?

Check `thread_context` for inbound messages:

```sql
SELECT stage, status, thread_context FROM conversations WHERE lead_id = <lead_id>
```

### Send Order is Critical

When approving backlogged drafts for the same lead, the send layer processes them in DB order (by message ID). The lower-stage draft (opener) has an earlier ID and goes first. **Verify this is correct for the situation:**

| Scenario | Send order | Safe? |
|----------|-----------|-------|
| Lead replied with connection acceptance only | Opener → Follow-up | ✅ Yes — opener introduces value, follow-up is natural next step |
| Lead engaged with substance (asked question, named problem) | Skip the opener, send follow-up only | ⚠️ Sending a cold opener after a substantive reply looks broken — consider rejecting the stage-1 draft and only sending from the current stage |

**For the connection-acceptance-only case** (most common): Sending the opener then the follow-up is fine. The opener lands as the value proposition, the follow-up lands as the next logical question. The recipient sees two messages in quick succession, which reads as efficient, not spammy.

### Pitfall: Don't Flag Backlogged Drafts as Errors

The health check and post-action inspection may flag "N drafts pending for lead X" if it checks for duplicate pending drafts. **Backlogged consecutive-stage drafts are not duplicates.** They are sequential messages waiting for the approval gate to clear. Only flag if:
- The drafts are at the **same stage** (duplicate generation bug)
- The drafts have the **same text** (copy-paste bug)
- The drafts are for an **already-advanced conversation** where the opener no longer makes conversational sense (lead asked a specific question, got a reply from Cedric, etc.)

## Telegram Poller: Accept Plain Commands, Not Just Reply-To

The Telegram approval poller must accept commands typed directly in the DM, not only as replies to bot messages. Cedric types `approve 33` or `reject 47` directly -- he does not use Telegram's reply feature.

**Wrong (only accepts reply-to-bot):**
```python
reply_to = msg.get('reply_to_message', {})
if not text or not reply_to:
    continue
from_user = reply_to.get('from', {})
if not from_user.get('is_bot', False):
    continue
```

**Right (accepts any command text in DM):**
```python
lower = text.lower()
if not (lower.startswith('approve') or lower.startswith('reject') or 
        lower.startswith('send') or lower.startswith('status')):
    continue
```

**Commands to support:**
- `approve <msg_id>` -- approve draft as-is
- `approve <msg_id> <edited text>` -- approve with edits
- `reject <msg_id>` -- reject draft
- `send` -- trigger sending all approved messages via Unipile
- `status` -- show current pipeline state

## Draft Quality: Flag Truncated or Broken Drafts Before Sending

The draft generator can produce broken text when personalization hooks are too long or malformed. Signs of a bad draft:

- Trailing fragments: text ending in "sa?", "th", "co" (cutoff mid-word)
- Incomplete sentences: no period, ends mid-thought
- Nonsense strings: raw HTML entities, unicode mangling, buffer overflow artifacts
- Unsubstituted `{first_name}` or `{hook}` template variables appearing verbatim in output

**When approving a draft (especially from Telegram `approve N`), scan the text first.** If it looks truncated or nonsensical, flag it to Cedric explicitly:

> "⚠️ Draft #47 looks truncated — ends with 'sa?' — likely broken personalization hook. Sending anyway or edit?"

**Do NOT silently send a broken draft.** Cedric's reputation is on the line.

**Root cause:** The draft generator feeds `personalization_hook` directly into the prompt. If the hook was scraped from a truncated LinkedIn post preview or comment, it carries the truncation through to the final text. Fix the hook at the source (scraper), not the draft.

### Hook Sanitization: Newlines Break Templates

**Observed bug (2026-06-08):** Scraped LinkedIn post comments contain `\n` characters from the original post formatting. When fed into the template without sanitization, the newline creates a line break mid-message:

```
"hey Brian, saw you on Tito Bohrt's post about Dear CMO / VP of Marketing,
This 'intent?"
```

**Fix — strip newlines from hooks before filling templates:**
```python
'hook': (lead.get('personalization_hook') or 'your recent work').replace('\n', ' ').strip(),
```

Also strip leading/trailing whitespace so the hook flows naturally into the template's trailing `?`. This sanitization should be applied to any scraped text field that feeds into a template variable (headline, about, comment text, etc.).

### Automated Hook Sanitization (Script: `scripts/clean_hook.py`)

A reusable importable module that sanitizes personalization hooks before
they reach the template filler. The `clean_hook()` function handles:
- Trailing ellipsis (`...` or `…`) — removes the last word too
- Bare word fragments (< 4 chars, no end punctuation) — strips them
- Newlines embedded in scraped text — replaced with spaces
- Falls back to `'your recent work'` when cleaned text is too short

**Does NOT strip complete short words** like "cold", "data", or "team".
Only strips fragments that are clearly truncation artifacts.

```python
from clean_hook import clean_hook

hook = clean_hook("saw you on Vanesa's post about I built a Fractional SDR with Claude Opu")
# Returns: "saw you on Vanesa's post about I built a Fractional SDR with Claude"
```

This is wired into `generate_draft.py` via the fills dict. Other components
(`check_draft_quality.py`, `approval_gate.py`) can import it directly.

**Import path** (from profile root):
```python
sys.path.insert(0, 'scripts')
from clean_hook import clean_hook
```

Or from within a skill script, use the relative path:
```python
sys.path.insert(0, '/root/.hermes/profiles/linkedin-setter/scripts')
```

### Connection Sender: Cron Timeout Math

**Updated June 9, 2026:** Delay reduced from 45-120s to 15-45s. Limit bumped from 3 to 5 per run.

**Rule of thumb for no_agent cron scripts:** Calculate max execution time as:

```
total_time = (N * api_call_time) + ((N-1) * max_delay)
```

Where:
- `api_call_time` ≈ 5s per Unipile API call
- `max_delay` = the largest sleep value in the script
- Cron timeout = 120s for no_agent scripts

For `send_connections.py` with 15-45s delays (updated June 9):
- N=5: total ≈ 5 + (4 × 45) + 5 = 190s avg (may exceed 120s sometimes)
- N=3: total ≈ 5 + (2 × 45) + 5 = 100s avg (safe)
- N=2: total ≈ 5 + 45 + 5 = 55s (always safe)

**Current configuration:** limit=5, delay=15-45s. At 6 runs/day (every 4h), this
yields up to 30 sends/day but the throttle caps at 20/day. Runs typically deliver
3-5 per run depending on how many the cap allows. The 120s timeout is a soft
limit — if a run exceeds it by a few seconds, the script still completes and the
throttle records the sends; only the cron driver sees a timeout error.

Connection sender tuning history:
- Original: limit=3, delay=45-120s, max 18/day
- June 9 patch: limit=5, delay=15-45s, hits 20/day cap reliably. 6 runs × 5 = 30 max but throttle caps at 20/day.

**Key insight from Cedric (June 9):** "We need to make sure we have A players queued for connection request so we max out the per profile per day." The bottleneck wasn't the sender itself — it was sourcing. Discovery now runs 2x/day, pulls 10 posts, batch LLM-scores, and only imports A-class. Connection sender picks from the best available at each run.

**Pitfall: wrapper-script config drift.** The skill docs document `limit=5, delay=15-45s` but the actual `run_connection_sender.py` wrapper script can have a hardcoded `limit=2` from a prior tuning cycle. This happened on June 10, 2026: the wrapper script was never updated when the limit was bumped from 2 to 5 on June 9. The sender ran 6x/day × 2 = 12/day max despite the 20/day cap. **Fix:** Every time the connection sender config changes, update BOTH the skill docs AND `scripts/run_connection_sender.py`. The wrapper script passes its limit as a positional arg: `sent = send_connection_requests(limit=N, ...)`.

A standalone script that scans pending drafts for quality issues before they reach Telegram:

```bash
cd ~/.hermes/profiles/linkedin-setter && python3 scripts/check_draft_quality.py
```

Outputs JSON with flagged drafts, exit code 10 on any quality issue. Integrate into the approval gate cron by running the check before sending each draft to Telegram:

```python
from check_draft_quality import check_drafts, check_text
flagged = check_drafts(pending_drafts)
for bad in flagged:
    print(f"Draft #{bad['id']} ({bad['full_name']}): {bad['quality']['detail']}")
```

Heuristics checked:
- Last-word truncation (fragment stubs like "th", "co", "sa?" at end)
- HTML entities (`&amp;`, `&lt;`, etc.)
- Unicode replacement chars
- Missing ending punctuation
- Buffer overflow artifacts

### Pitfall: Import Path When Running from the Skills Directory

The script lives at `skills/linkedin-outreach/scripts/check_draft_quality.py` but imports `from db_schema import get_conn` — and `db_schema` is at `scripts/db_schema.py`, not in that subtree. Running it directly:

```bash
python3 skills/linkedin-outreach/scripts/check_draft_quality.py
```

fails with `ModuleNotFoundError: No module named 'db_schema'`.

**Fix — set PYTHONPATH before running:**

```bash
cd ~/.hermes/profiles/linkedin-setter && \
PYTHONPATH=scripts python3 skills/linkedin-outreach/scripts/check_draft_quality.py
```

From the project root (scripts/) directory, the `cd` + simple path variant also works because the script's `sys.path.insert(0, os.path.dirname(...))` resolves to the wrong place:

```bash
cd ~/.hermes/profiles/linkedin-setter && \
PYTHONPATH=/root/.hermes/profiles/linkedin-setter/scripts python3 \
  /root/.hermes/profiles/linkedin-setter/skills/linkedin-outreach/scripts/check_draft_quality.py
```

**Integration into approval gate cron:** When calling the quality check before pushing drafts to Telegram, import the module directly (not the standalone script) using the same PYTHONPATH approach in the cron wrapper.

### Pitfall: Quality Check Not Wired Into Approval Gate

The `check_draft_quality.py` script exists in the skill directory but is **NOT imported or called anywhere in the production pipeline**. The approval gate (`approval_gate.py`) pushes drafts to Telegram without running `check_text()` on them first. This means truncated or broken drafts reach Cedric un-flagged.

**Observed failure (2026-06-07):** Two stage-1 openers reached Telegram with truncated personalization hooks:
- Draft #48 (John Kitsmiller): ends with "Opu?" — cutoff from "Claude Opus"
- Draft #50 (Ivan La Rosa): ends with "sa?" — mid-word cutoff

Neither was flagged before delivery. Cedric saw broken text with no warning.

**Fix — wire it into `approval_gate.py`:**
```python
# At top of queue_drafts_for_approval()
from scripts_dir_path.skills.linkedin_outreach.scripts.check_draft_quality import check_drafts
# Or from the profile root with PYTHONPATH set

flagged = check_drafts(drafts)
for bad in flagged:
    print(f"Draft #{bad['id']} ({bad['full_name']}): {bad['quality']['detail']}")
    # Append quality warning to the draft text before Telegram delivery
```

**Short-term workaround:** Before approving a draft via Telegram, scan the text for:
- Ends with a word fragment: `'Opu?'`, `'sa?'`, `'th'`, `'co'` — flag as truncation
- No ending period — note possible cutoff
- HTML/unicode artifacts — flag as broken

See `references/truncated-hook-patterns.md` in this skill for the full gallery of observed truncation signatures.

## Approve+Send Auto-Chaining

When Cedric types `approve N` in Telegram, the agent should run **both** the approve and the send in one sequence:

1. `approve N` — marks message status = `approved`
2. `send` — sends ALL approved (unsent) messages via Unipile, including the just-approved one

**Do NOT approve and then stop, waiting for Cedric to type `send` separately.** Cedric's "approve" means "I've reviewed this, send it now."

**Implementation:** When handling `approve N` internally (not via Telegram poller), chain both commands:
```python
handle_approval_command(f"approve {msg_id}")
count = send_approved_via_unipile()
print(f"Sent {count} messages via Unipile.")
```

The Telegram poller already handles `approve` and `send` as separate commands for Cedric typing directly, but when the agent is driving, it chains them.

### Pitfall: Approve First (Commit), Then Send — Retry Safety

When chaining approve+send **inline** (not via the approval_gate.py functions), always set status='approved' in the DB **before** attempting the Unipile send. The SQL UPDATE is idempotent and fast — if the send fails (connection refused, wrong field name, rate limit), the approval is persisted and you can retry the send without losing the draft.

**Wrong pattern (send first, risk losing the draft):**
```python
resp = requests.post(...)  # send to Unipile
if resp.ok:
    c.execute("UPDATE messages SET status = 'sent' WHERE id = ?", (msg_id,))
    # If send succeeds but DB update fails: draft is in limbo — sent but not tracked
```

**Right pattern (approve first, then attempt send):**
```python
c.execute("UPDATE messages SET status = 'approved' WHERE id = ?", (msg_id,))
conn.commit()  # draft is now safe — retryable if send fails

resp = requests.post(...)  # send to Unipile
if resp.status_code in (200, 201):
    c.execute("UPDATE messages SET status = 'sent', sent_at = datetime('now') WHERE id = ?", (msg_id,))
    conn.commit()
else:
    # Approval is preserved. Next tick or manual intervention can retry.
    log(f"Send failed for msg {msg_id}, approval persisted. Will retry.")
```

**Why this matters:** Unipile calls can fail mid-sequence for multiple reasons — wrong field name (`attendees` vs `attendees_ids`), missing `account_id` param, port down, stale API key. If you haven't committed the approval first, any of these failures loses the draft entirely — no record of what Cedric approved. Approve-first means a terminal error only costs the send attempt, not the approval decision.

### Pitfall: Verify the DB Update After a Successful Unipile Send

The Unipile `POST /chats` response for a new conversation looks like:
```json
{"object": "ChatStarted", "chat_id": "<id>", "message_id": "<id>"}
```

The chat ID lives at result['chat_id'] — **not** result['id']. A naive check like result.get('id') returns empty, the 201 status code is treated as "sent OK", but the DB status stays 'approved' (or nothing gets written). Always verify the DB was updated:

```python
resp = requests.post(...)
result = resp.json()
if resp.status_code in (200, 201) and result.get('chat_id'):
    c.execute("UPDATE messages SET status = 'sent', sent_at = datetime('now') WHERE id = ?", (msg_id,))
    conn.commit()
    # Verify:
    updated = c.execute("SELECT status FROM messages WHERE id = ?", (msg_id,)).fetchone()
    if updated and updated[0] != 'sent':
        c.execute("UPDATE messages SET status = 'sent', sent_at = datetime('now') WHERE id = ?", (msg_id,))
        conn.commit()
elif resp.status_code == 200:
    # Existing-chat reply (POST /chats/{chat_id}/messages) returns message_id only
    if result.get('message_id'):
        c.execute(...)
```

### Pitfall: Prefer `send_approved_via_unipile()` Over Raw API Calls

The functions `handle_approval_command()` and `send_approved_via_unipile()` in
`approval_gate.py` are the correct way to send. They handle env loading,
profile fetching, `provider_id` extraction, and DB updates.

If those functions can't be called from your context (import path issues, env
not loaded), fall back to raw `requests`. **But first: read `references/unipile-direct-send.md`.** That reference already documents the correct field names (`attendees_ids`, not `attendees`), the `account_id` query param requirement, the response shape (`chat_id` at root), and the correct base URL pattern from `.env`. It was written after the June 7 session where these same pitfalls were discovered. Wasting time rediscovering them in a later session is a signal you did not consult the reference before writing code.

## Draft Queuing

Every message draft is queued with:
- lead_id, conversation_id, stage
- draft_text, opener_variant
- thread_context (last 3 messages)
- timestamp

Cedric approves via Telegram before sending.
