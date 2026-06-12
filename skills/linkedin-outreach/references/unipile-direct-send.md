# Unipile Direct DM Sending (Raw Terminal Context)

When sending DMs from a raw terminal context (using `requests` directly instead
of the `api.request()` wrapper), the Unipile response structure differs from
what the internal client returns.

## Profile Response Structure

The `api.request()` wrapper in `unipile_client.py` wraps responses as:
```json
{"status": 200, "data": <actual_body>, "error": null}
```

**Raw `requests.get()` skips that wrapper.** The actual Unipile response has
`provider_id` and `network_distance` at the TOP level — NOT inside a `data` key:

```json
{
  "object": "UserProfile",
  "provider": "LINKEDIN",
  "provider_id": "ACoAAANRzFYBKDoIEeW9Ux35K_NhXGmo3VFXJNo",
  "public_identifier": "lorenzomelato",
  "first_name": "Lorenzo",
  "last_name": "Melato",
  "headline": "CEO & Technology Leader",
  "is_relationship": true,
  "network_distance": "FIRST_DEGREE",
  "is_self": false,
  ...
}
```

**Key fields (at root level, not nested):**
- `provider_id` — the internal LinkedIn member ID needed for send payloads
- `network_distance` — `"FIRST_DEGREE"` or `"SECOND_DEGREE"` etc.
- `public_identifier` — the LinkedIn URL slug (e.g. `lorenzomelato`)

There is NO `data` key in the raw response. The entire response IS the data.

## Endpoint: First Message vs Existing Chat

**First message (no chat exists yet) — use `POST /chats`:**
```python
payload = {
    'account_id': 'ULqyubVUQFijEEczkgMycQ',
    'text': 'hey lorenzo, ...',
    'attendees_ids': provider_id,   # ← internal member_id from profile
}
resp = requests.post(f'{BASE}/chats', headers=headers, json=payload, timeout=30)
# Returns 201 with chat_id
```

**Reply in an existing chat — use `POST /chats/{chat_id}/messages`:**
```python
payload = {
    'account_id': 'ULqyubVUQFijEEczkgMycQ',
    'text': 'your message text',
}
resp = requests.post(f'{BASE}/chats/{chat_id}/messages', headers=headers, json=payload, timeout=30)
```

**Wrong — 404 error:** Using `POST /chats/{public_id}/messages` for a first
message returns `"Chat not found"` (404). The chat doesn't exist yet — must
create it via `POST /chats` with `attendees_ids`.

## Full Send Sequence (Terminal Context)

```python
import os, json, requests, urllib.parse, time

API_KEY = os.environ['UNIPILE_API_KEY']
BASE = os.environ['UNIPILE_BASE_URL']
ACCOUNT_ID = 'ULqyubVUQFijEEczkgMycQ'
public_id = 'lorenzomelato'

headers = {
    'X-API-KEY': API_KEY,
    'accept': 'application/json',
    'content-type': 'application/json',
}

# Step 1: Get profile → verify 1st-degree + get provider_id
resp = requests.get(
    f'{BASE}/users/{urllib.parse.quote(public_id)}?account_id={ACCOUNT_ID}',
    headers=headers, timeout=15
)
profile = resp.json()

# Fields are at root level (not wrapped in 'data')
if profile.get('network_distance') != 'FIRST_DEGREE':
    print('BLOCKED: Not a first-degree connection')
    exit(1)

provider_id = profile.get('provider_id')
if not provider_id:
    print('ERROR: No provider_id found')
    exit(1)

# Step 2: Send the DM (first message → POST /chats)
text = 'hey lorenzo, ...your message...'
payload = {
    'account_id': ACCOUNT_ID,
    'text': text,
    'attendees_ids': provider_id,
}
send_resp = requests.post(
    f'{BASE}/chats', headers=headers, json=payload, timeout=30
)

if send_resp.status_code in (200, 201):
    result = send_resp.json()
    chat_id = result.get('chat_id', '')
    print(f'Sent! chat_id={chat_id}')

    # Update DB
    import sqlite3
    conn = sqlite3.connect('data/conversations.db')
    c = conn.cursor()
    ts = time.strftime('%Y-%m-%dT%H:%M:%S')
    c.execute(
        "UPDATE messages SET status='sent', sent_text=?, sent_at=? WHERE id=?",
        (text, ts, msg_id)
    )
    conn.commit()
    conn.close()
```

## Env Loading in Terminal

When sourcing `.env` before a Python heredoc, export env vars first:

```bash
cd /root/.hermes/profiles/linkedin-setter && source .env && python3 -c "
import os
API_KEY=os.env...BASE = os.environ['UNIPILE_BASE_URL']
# ... proceed with send
"
```

The `source .env` makes variables available to the Python process's environment.
