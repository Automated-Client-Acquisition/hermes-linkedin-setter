# Unipile API Endpoints — Acceptance Detection Quirks

Documented June 2026 via live testing. Verify current behavior before relying.

## `/users/relations`
Accepts: `GET` with `account_id`
Returns: List of connections with `public_id` (URL slug like `bill-gates-123`), `url` (full profile URL)
Note: Does NOT reliably return `created_at`. Missing or stale for most records.
Critical: `added_recent` sort returns OLDEST first, not newest. Completely useless for finding recent acceptances.
Behavior: Returns all connections. For accounts with 1500+ connections, first page is 50 items. Need pagination via `limit`/`offset` but `limit=1000` works in practice.

## `/users/invitations/sent`
Result: `404 Not Found` (June 2026)

## `/users/invitations`
Result: Returns empty list `[]` even when pending invites exist (June 2026)

## `/users/{public_id}`
Accepts: `GET` with `account_id`
Returns: Full profile with `network_distance` field
Values seen:
- `FIRST_DEGREE` — connected, safe to message
- `SECOND_DEGREE` — not connected, send will fail
- API errors (e.g., 422) — treat as not connected
Use case: Live 1st-degree verification before sending any DM.

## Webhooks

### `new_relation`
Delay: up to 8 hours. Unipile polls LinkedIn at random intervals to avoid detection. Slower than 5-minute cron polling.

### `new_message`
Latency: Real-time. Fires instantly on inbound messages.
Important caveat: Does NOT fire for blank connection request acceptances. Blank invites do not create a chat thread on LinkedIn, so there is no "new message" event.
Recommendation: Use this webhook for inbound DM replies only. Do NOT rely on it for acceptance detection.
