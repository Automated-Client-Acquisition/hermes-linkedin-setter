# Unipile Webhook Registration — Exact Procedure

Last verified: June 2026. Unipile API version: `/api/v1/webhooks`.

## Prerequisites

1. API base URL (e.g., `https://api13.unipile.com:14389/api/v1`)
2. API key (`X-API-KEY` header)
3. Public webhook endpoint reachable from Unipile's servers

## Standalone Receiver Pattern (Avoid Gateway Restart)

Restarting the Hermes gateway to enable `WEBHOOK_ENABLED=true` kills the active Telegram session. For webhook endpoints that must coexist with an active Telegram gateway:

```python
from http.server import HTTPServer, BaseHTTPRequestHandler
PORT = 8645  # New port, keep Hermes gateway on its existing port

class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        # parse body, verify auth, process event
        pass

server = HTTPServer(('0.0.0.0', PORT), Receiver)
server.serve_forever()
```

**Expose locally via cloudflared** (testing only, URL rotates):
```bash
/tmp/cloudflared tunnel --url http://localhost:8645
# Gives: https://<random>.trycloudflare.com/webhooks/<route>
```

**For production:** Use a named Cloudflare tunnel, ngrok with reserved domain, or a persistent reverse proxy.

## Register via API

### 1. Register `messaging` webhook (inbound replies)

```bash
curl -X POST https://<BASE>/api/v1/webhooks \
  -H 'X-API-KEY: <KEY>' \
  -H 'content-type: application/json' \
  -d '{
    "request_url": "https://<PUBLIC_URL>/webhooks/unipile-message",
    "source": "messaging",
    "headers": [
      {"key": "Content-Type", "value": "application/json"},
      {"key": "Unipile-Auth", "value": "<YOUR_SECRET>"}
    ]
  }'
```

Response:
```json
{"object": "WebhookCreated", "webhook_id": "91quRtxFT1OyLG12ru42ZA"}
```

### 2. Register `users` webhook (new relations / acceptances)

```bash
curl -X POST https://<BASE>/api/v1/webhooks \
  -H 'X-API-KEY: <KEY>' \
  -H 'content-type: application/json' \
  -d '{
    "request_url": "https://<PUBLIC_URL>/webhooks/unipile-message",
    "source": "users",
    "headers": [
      {"key": "Content-Type", "value": "application/json"},
      {"key": "Unipile-Auth", "value": "<YOUR_SECRET>"}
    ]
  }'
```

Response:
```json
{"object": "WebhookCreated", "webhook_id": "9yCQV33WR4OWaFLkVHQVog"}
```

## Authentication in Receiver

Unipile sends the `Unipile-Auth` header with the exact value provided at registration. Verify it on every request:

```python
auth = self.headers.get('Unipile-Auth', '')
if auth != WEBHOOK_SECRET:
    self.send_response(401)
    self.end_headers()
    return
```

**Note:** Unipile API-created webhooks do NOT send a signed HMAC. The custom header is the only auth mechanism. Dashboard-created webhooks may differ.

## Event Dispatching

Both `messaging` and `users` webhooks can hit the same endpoint. Route by `event` field:

```python
event = payload.get('event', '')
if event == 'new_relation':
    handle_acceptance(payload)
elif event == 'message_received':
    handle_reply(payload)
else:
    pass  # unhandled
```

## Webhook Types Reference

| `source` | Event | Latency | Use Case |
|----------|-------|---------|----------|
| `messaging` | `message_received` | Real-time | Inbound DM replies |
| `users` | `new_relation` | Up to 8h | Connection acceptances (blank invites: see below) |
| `account_status` | varies | varies | Account health |

## Critical: Blank Invites + `new_relation` Webhook

Blank connection requests do NOT create a chat thread on LinkedIn. This means:
- `new_message` webhook: **never fires** for blank invite acceptances
- `new_relation` webhook: fires, but **up to 8h delayed** (slower than 5-minute polling)

**Recommendation:**
- **Acceptances:** Keep 5-minute cron polling with stateful delta tracking (`/users/relations`). The webhook is too slow.
- **Replies:** Use `new_message` webhook for real-time inbound detection. Supplements the poller.

The webhook receiver should handle both event types, but measure latency. If `new_relation` fires faster than 10 minutes, it may be worth switching to webhook-only. As of June 2026, it is not.

## Retry Behavior

Unipile makes 5 retry attempts on non-200 responses, with incremental delay. Always return HTTP 200 even on processing errors (log internally, respond 200). This prevents retry storms.

```python
except Exception as e:
    self.send_response(200)
    self.wfile.write(b'{"ok": false}')
```
