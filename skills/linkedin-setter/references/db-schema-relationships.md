# DB Schema: Table Relationships & Join Patterns

`conversations.db` — SQLite at `/root/.hermes/profiles/linkedin-setter/data/conversations.db`

## Entity-Relationship Diagram (text)

```
leads ──1:N──> conversations ──1:N──> messages
                 │
                 └── funnel_stats (aggregated, no FK)
```

## Table Relationships

| Source Table | FK Column | Target Table | Target PK | Cardinality |
|---|---|---|---|---|
| `conversations` | `lead_id` | `leads` | `id` | Many:1 (one lead → many convos) |
| `messages` | `conversation_id` | `conversations` | `id` | Many:1 (one convo → many messages) |
| `funnel_stats` | (none) | — | — | Standalone aggregate table, no FK |

## Common Join Patterns

### Get lead name for a message
```
messages → conversations → leads
```
```sql
SELECT m.id, l.full_name, m.draft_text, m.status
FROM messages m
JOIN conversations c ON m.conversation_id = c.id
JOIN leads l ON c.lead_id = l.id
WHERE m.status = 'notified';
```

### Get all messages for a specific lead
```
leads → conversations → messages
```
```sql
SELECT l.full_name, m.draft_text, m.status, m.notified_at
FROM leads l
JOIN conversations c ON c.lead_id = l.id
JOIN messages m ON m.conversation_id = c.id
WHERE l.id = ?;
```

### Get conversations by stage with lead info
```
conversations → leads
```
```sql
SELECT c.id, l.full_name, l.linkedin_url, c.stage, c.stage_name
FROM conversations c
JOIN leads l ON c.lead_id = l.id
ORDER BY c.stage;
```

## Table Schemas (Key Columns)

### `leads`
- `id` — PK, referenced by `conversations.lead_id`
- `full_name` — display name (NOT `name`, not `lead_name`)
- `first_name`, `last_name` — split components
- `linkedin_url` — profile URL
- `icp_score` — 0-100 relevance score
- `source` — where this lead came from (e.g. `viral_post`, `sec_filing`)
- `personalization_hook` — the hook text used for opener

### `conversations`
- `id` — PK, referenced by `messages.conversation_id`
- `lead_id` — FK → `leads.id`
- `stage` — integer stage (0=connect, 1=open, 2=responded, etc.)
- `stage_name` — human-readable stage label
- `status` — active/closed/disqualified

### `messages`
- `id` — PK
- `conversation_id` — FK → `conversations.id` (NOT a `lead_id` directly)
- `direction` — `outbound` / `inbound`
- `stage` — which stage this message was sent at
- `draft_text` — original draft
- `approved_text` — Cedric's edited version (if any)
- `sent_text` — what actually went over the wire
- `status` — `draft` / `notified` / `approved` / `sent` / `rejected`
- `notified_at` — when Cedric was notified via Telegram
- `sent_at` — when message was actually sent
- `opener_variant` — A/B test variant tag

## Common Mistakes

1. **Wrong FK table**: `messages` has `conversation_id`, NOT `lead_id`. Joining `messages` to `leads` requires a two-hop join through `conversations`.
2. **Wrong name column**: Leads use `full_name`, never `name` or `contact_name`.
3. **Wrong text column**: Messages store draft/approved/sent separately — use `draft_text` for pre-approval reads, `sent_text` for post-send verification.
