# Tracking Doc Section Template — Per-Run Update

> ⚠️ **CRITICAL: Pipe-prefix count must match the actual file.**
> The template below uses `{{PREFIX}}` as a placeholder — replace it with the
> actual pipe-prefix count from the tracking doc (grep the file to find it).
> EVERY line in a table-formatted cell carries the same pipe prefix: headers,
> blank lines, bullet points, and continuation lines. Omitting pipes from body
> lines while keeping them on headers will break table formatting.
>
> Quick check: `grep -n "^|*## Last Run" /path/to/tracking.md`
> The output shows the exact prefix (e.g., `|||## Last Run` = 3 pipes).

Copy-and-paste pattern for the Last Run section. Fill values from live DB queries.
Use `patch()` to replace the old Last Run block (anchor on the `{{PREFIX}}## Last Run` header
line through the Notable line) — never `write_file()` the whole doc.

## Last Run Block

Replace this entire block via patch each cycle:

```
{{PREFIX}}## Last Run ({{TIMESTAMP}} UTC)
{{PREFIX}}
{{PREFIX}}- Reply monitor: {{processed}}/{{total}} processed ({{detail}})
{{PREFIX}}- Telegram approval poller: {{N}} commands processed ({{detail}})
{{PREFIX}}- Draft quality check: {{see below — freeze vs normal}}
{{PREFIX}}- Health check: {{pass/warn/fail}}, {{warn_count if any}}
{{PREFIX}}- Post-action inspection: {{stage_0}} stage 0, {{stage_1_plus}} stage 1+, {{sent}} sent, {{notified}} notified
{{PREFIX}}- Errors: {{None or description}}
{{PREFIX}}- Notable: {{freeze status, truncation flags, anomalies}}
```

## Draft Quality Check (two formats — pick one per run)

### Normal run (no freeze, new drafts to check):
```
{{PREFIX}}- Draft quality check: {{N}}/{{M}} flagged truncated
{{PREFIX}}  (#{{id}}: ends "{{stub}}" — {{pattern}}
{{PREFIX}}   #{{id}}: ends "{{stub}}" — {{pattern}})
```

### Sustained freeze (3+ consecutive runs, same drafts):
```
{{PREFIX}}- Draft quality check: Same truncation patterns as previous {{N}} runs — no new quality issues detected.
{{PREFIX}}  (Draft #{{id}}: ends "{{stub}}" — same as run {{N}}
{{PREFIX}}   Draft #{{id}}: ends "{{stub}}" — same as run {{N}})
```

## Freeze Status (required every run — first-class block, not comments)

### Two-mode freeze detection — choose the mode(s) that apply:

```
{{PREFIX}}- Notable: ⚠️ SUSTAINED FREEZE — {{N}}+ consecutive runs (~{{X.X}}h duration).
{{PREFIX}}  Full pipeline freeze — every metric unchanged
{{PREFIX}}  (stage_0={{N}}, stage_1+={{N}}, sent={{N}}, notified={{N}}).
{{PREFIX}}  Oldest draft age: ~{{X.X}}h (Draft #{{id}}). 24h stale re-notify at ~{{time}}.
```

### If only the approval gate is frozen (connection sender still active):
```
{{PREFIX}}- Notable: ⚠️ APPROVAL GATE FREEZE — {{N}}+ consecutive runs.
{{PREFIX}}  Pipeline partially active (connection sender running, sent={{N}}).
{{PREFIX}}  Same {{N}} drafts pending ~{{X.X}}h. No approval action.
```

### If freeze just broke:
```
{{PREFIX}}- Notable: Freeze broken — {{cap-reset send / Cedric approved / etc}}.
{{PREFIX}}  Full pipeline freeze: broken. Approval gate freeze: {{status}}.
```

## Drop-in Tables (DB-to-Doc)

### Active Conversations
```
| Name | Company | Stage | Account | Last Contact |
|------|---------|-------|---------|-------------|
| {{full_name}} | {{company}} | {{stage}} ({{stage_name}}) | {{account}} | {{date}} |
```

### Pending Drafts
```
| ID | Lead | Stage | Status | Issue |
|-----|------|-------|--------|-------|
| #{{id}} | {{full_name}} | {{stage}} | {{status}} | ⚠️ {{issue or —}} |
```

### Throttle Status
```
| Account | Used | Limit | Remaining |
|---------|------|-------|-----------|
| Cedric (FR) | {{N}} | 20 | {{N}} |
| Cedric (US) | {{N}} | 20 | {{N}} |
| Global | {{N}} | 35 | {{N}} |
```
