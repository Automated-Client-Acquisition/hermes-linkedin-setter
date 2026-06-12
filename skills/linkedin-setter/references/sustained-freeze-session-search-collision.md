# session_search Keyword Collision with Skill Documentation

## Observed Failure (2026-06-08 00:05 UTC)

During sustained freeze detection (step 9), the recommended session_search query
failed to return prior cron sessions because the query keywords appear in the
skill documentation itself.

**Query used:**
```python
session_search(query="sustained freeze post_action_inspection stage_0 stage_1",
               limit=5, sort="newest")
```

**Result:** Only the current session was returned as a match. The user message
contained the full skill content (loaded at cron start), which includes the
recommended query string verbatim. FTS5 matched on that, and the `limit=5` result
set filled entirely with the current session. No prior cron reports were returned.

**Follow-up attempt:**
```python
session_search(query="SUSTAINED FREEZE consecutive runs", limit=5, sort="newest")
```

Same result — the skill documentation's step-9 section contains the string
"SUSTAINED FREEZE" and "consecutive runs" as explanatory text in the
Reporting Treatment table. Another hit on the current session.

**Resolution path:**
1. The Obsidian tracking doc (`linkedin-dm-setter-tracking.md`) was used as the
   fallback source of truth — it contained the freeze counter from the last
   recorded run ("10+ consecutive runs").
2. The tracking doc is updated every cron cycle, so it reliably carries the
   latest freeze counter forward.
3. Incremented by 1 for the current run → "11+ consecutive runs".

## Root Cause

FTS5 in SQLite does not distinguish between the user message (which loads the
full skill content) and the assistant message (the actual run report). When
the skill documentation contains the exact keywords being searched for, the
current session's user message scores higher than prior sessions' assistant
messages — especially with `sort="newest"` biasing toward recent timestamps.

The skill content is loaded as the FIRST message of every cron session. Any
search for keywords that appear in the skill docs will match this message first.

## Working Alternatives

### A. Output-Only Keywords

Search for patterns that ONLY appear in the assistant's run report, never in
the skill documentation:

```python
# The freeze counter format from prior reports
session_search(query="consecutive runs without change", limit=3, sort="newest")

# The freeze report header format
session_search(query="SUSTAINED FREEZE —", limit=3, sort="newest")
```

Neither "consecutive runs without change" nor "SUSTAINED FREEZE —" (with
the m-dash) appear in the skill documentation.

### B. Tracking Doc (best — always prefer)

The Obsidian tracking doc is the most reliable source because it's updated
every cron cycle and survives across sessions:

```bash
grep -A3 "SUSTAINED FREEZE" /root/obsidian-vault/.../linkedin-dm-setter-tracking.md
```

Extract the counter with: `"(\d+)\+? consecutive runs"`

**Pitfall — full session reads are impractical for freeze counting.**
Reading a full cron session via `session_search(session_id=...)` returns 150-200KB
because the skill-doc user message dominates. You cannot extract a freeze counter
by scrolling through this. The tracking doc grep is always faster and more reliable.

**session_search role in freeze detection: identity confirmation only.**
Use the browse shape to confirm the prior cron ran and check its source/title.
Then read the tracking doc for the counter:

```python
results = session_search(limit=5)
prior_cron = [r for r in results if r.get("source") == "cron"][1]  # skip current
# Confirm it ran, then grep the tracking doc
```

### C. Browse + Filter

Use the browse shape to get recent sessions, then filter for cron sources
and inspect each one's initial assistant message:

```python
results = session_search(limit=10)
for r in results:
    if r.get("source") == "cron":
        # Read bookend_start messages for freeze state
        ...
```

### D. Exclude Current Session by ID

```python
current = session_search(limit=1)
my_id = current[0]["session_id"]
results = session_search(query="freeze", limit=5)
prior_results = [r for r in results if r["session_id"] != my_id]
```

## Prevention

- Never use query keywords that appear in step 9's documentation text
- When adding new documentation that includes query examples, use placeholders
  (e.g., `<freeze_keyword>`) that won't collide with real session content
- Always prefer the tracking doc as the default for freeze detection;
  session_search is for confirmation (did the prior run succeed?), not for
  counter extraction. Reading full cron sessions is impractical (150-200KB
  per session).

## Keywords That COLLIDE with Skill Docs

These appear in `linkedin-setter` skill documentation and should NOT be
used as session_search queries for freeze detection:

- `sustained freeze`
- `post_action_inspection`
- `stage_0`
- `stage_1`
- `consecutive runs` (appears in Reporting Treatment table)
- `SUSTAINED FREEZE` (appears in reporting treatment)
- `freeze duration` (appears in reporting treatment)

## Keywords That WORK (only in output reports)

- ``consecutive runs without change` (exact quote — never in docs)
- `SUSTAINED FREEZE —` (with em dash — never in docs)
- `APPROVAL GATE FREEZE` (narrow freeze type — never in docs)
- `freeze was new — start counting from 1` (long unique string — never in docs)
