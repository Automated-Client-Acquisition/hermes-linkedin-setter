# Unipile Webhook Registration and Receiver Setup

Reference for registering real-time webhooks with Unipile and keeping them alive.

## Registering Webhooks via API

**Actual API format (not the old `type`/`source: webhook` format):**

**Endpoint:** `POST https://{UNIPILE_BASE_URL}/webhooks`

**Headers:**
- `X-API-KEY: {UNIPILE_API_KEY}`
- `Content-Type: application/json`

**Payload:**
```json
{
  "name": "linkedin-setter-messaging",
  "source": "messaging",
  "events": ["message_received"],
  "request_url": "https://your-tunnel.trycloudflare.com/webhooks/unipile-message",
  "headers": [
    {"key": "Content-Type", "value": "application/json"},
    {"key": "Unipile-Auth", "value": "aca-webhook-2026"}
  ],
  "format": "json"
}
```

**Fields:**
- `name`: human-readable label (shows in Unipile dashboard)
- `source`: `"messaging"` (for inbound replies) or `"users"` (for new connections)
- `events`: array — `["message_received"]` or `["new_relation"]`
- `request_url`: publicly reachable HTTPS endpoint that receives POSTs
- `headers`: **array of `{key, value}` objects** — NOT a flat dict. This tripped us up — some libraries send `{"key":"val"}` which Unipile misinterprets as having literal dict keys.
- `format`: `"json"` or `"form"`

**Listing webhooks:**
```
GET https://{UNIPILE_BASE_URL}/webhooks
Header: X-API-KEY: {key}
```

**Deleting a webhook:**
```
DELETE https://{UNIPILE_BASE_URL}/webhooks/{webhook_id}
Header: X-API-KEY: {key}
```

## Common Failure Modes (found the hard way)

### 1. Auth Secret Mismatch

The `Unipile-Auth` header value sent by Unipile must EXACTLY match what the webhook server checks.

**How this breaks:** The profile `.env` has `WEBHOOK_SECRET=aca-webhook-2026` but the webhook server code defaults to `aca-webhook-secret-2026` (different string). Unipile webhooks registered with the default don't match the env override.

**Fix:** Always verify the running server's actual secret:
```bash
python3 -c "
with open('/proc/$(pgrep -f webhook_server.py | head -1)/environ', 'rb') as f:
    for chunk in f.read().split(b'\x00'):
        if chunk.startswith(b'WEBHOOK_SECRET'):
            print(chunk.decode())
"
```
Then register webhooks with that exact value in the headers.

### 2. Tunnel URL Goes Stale

Cloudflare quick tunnels get a **new random URL every restart**. The running cloudflared can crash from quic connection errors (common with ephemeral tunnels), and `start_services.sh` spawns a replacement with a completely different URL. Unipile keeps POSTing to the old dead URL.

**Symptoms:** Webhook server returns 200 directly (`curl localhost:8645/...` with correct auth) but returns 000/connection refused through the tunnel. Health endpoint works locally but not through the cloudflare URL.

**Fix pattern:** The `register_webhooks.py` script deletes all existing webhooks and creates new ones pointing to the current tunnel URL. `start_services.sh` calls it automatically when it detects a new cloudflared startup.

### 3. Wrong HTTP Method / Path

The webhook server only accepts `POST /webhooks/unipile-message`. A `GET /` or `GET /health` (before we added it) returns 501. Unipile sends POSTs — but if you manually test with `curl` without `-X POST`, you get 501 and think the server is broken.

### 4. `WEBHOOK_SECRET` Not in Process Env

If the webhook server starts from a shell that hasn't loaded the profile `.env`, the env var `WEBHOOK_SECRET` is missing. The code's default `aca-webhook-secret-2026` kicks in, which doesn't match what's registered with Unipile.

**Fix:** The webhook server now loads the profile `.env` at startup (line 20-30 of `webhook_server.py`):
```python
PROFILE_ENV = os.path.join(os.path.dirname(SCRIPT_DIR), '.env')
if os.path.exists(PROFILE_ENV):
    for line in open(PROFILE_ENV, ...):
        k, v = line.split('=', 1)
        if k not in os.environ:
            os.environ[k] = v
```

## Standalone Receiver Server

The actual implementation uses Python `http.server`, not Bottle. The server runs on port 8645.

**Minimal server (as implemented):**

```python
from http.server import HTTPServer, BaseHTTPRequestHandler
import json, os

WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET', 'aca-webhook-secret-2026')

class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'ok'}).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path != '/webhooks/unipile-message':
            self.send_response(404)
            self.end_headers()
            return
        
        auth = self.headers.get('Unipile-Auth', '')
        if auth != WEBHOOK_SECRET:
            self.send_response(401)
            self.end_headers()
            return
        
        # Process payload...
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

HTTPServer(('0.0.0.0', 8645), WebhookHandler).serve_forever()
```

**Health endpoint added at `GET /health`** — returns `{"status":"ok","server":"aca-webhook","uptime":"..."}`. Use this for monitoring instead of the webhook POST endpoint.

## Webhook Infrastructure Maintenance

### The Tunnel URL Problem

Cloudflare quick tunnels are ephemeral. Each restart generates a new random URL like `https://{random-words}.trycloudflare.com`. The `start_services.sh` cron job (every 10 min) handles this:

1. Checks if cloudflared is running via `pgrep -f "cloudflared tunnel"`
2. If not running, starts a new one
3. Waits up to 30s for the URL to appear in the log
4. Extracts the URL with: `grep -oP 'https://[a-z-]+\.trycloudflare\.com'`
5. Calls `register_webhooks.py <url>` to update Unipile

### The `register_webhooks.py` Script

Located at `~/.hermes/profiles/linkedin-setter/scripts/register_webhooks.py`.

Usage: `python3 register_webhooks.py <full_webhook_url>`

It:
1. Reads Unipile credentials from SDR `.env`
2. Finds the webhook server PID via `pgrep -f webhook_server.py`
3. Reads `WEBHOOK_SECRET` from the running process's `/proc/{pid}/environ`
4. Lists and deletes ALL existing Unipile webhooks
5. Creates 2 new webhooks:
   - `linkedin-setter-messaging` (source: messaging, events: message_received)
   - `linkedin-setter-users` (source: users, events: new_relation)

### Manual Tunnel Restart + Re-registration

If the tunnel dies and the cron hasn't caught up yet:

```bash
# 1. Kill stale cloudflared
pkill -f "cloudflared tunnel"

# 2. Start fresh
/tmp/cloudflared tunnel --url http://localhost:8645 &

# 3. Wait for URL, extract it
sleep 8
TUNNEL_URL=$(grep -oP 'https://[a-z-]+\.trycloudflare\.com' /tmp/linkedin-setter-services/cloudflared_new.log)

# 4. Re-register
python3 /root/.hermes/profiles/linkedin-setter/scripts/register_webhooks.py "$TUNNEL_URL/webhooks/unipile-message"
```

### Verifying End-to-End

```bash
# Test locally (no tunnel needed)
curl -s -X POST http://localhost:8645/webhooks/unipile-message \
  -H "Content-Type: application/json" \
  -H "Unipile-Auth: aca-webhook-2026" \
  -d '{"event":"test"}'
# Expected: {"ok": true}

# Test through tunnel
curl -s -X POST "https://{tunnel-url}.trycloudflare.com/webhooks/unipile-message" \
  -H "Content-Type: application/json" \
  -H "Unipile-Auth: aca-webhook-2026" \
  -d '{"event":"test"}'
# Expected: {"ok": true}

# Health check
curl -s http://localhost:8645/health
# Expected: {"status":"ok","server":"aca-webhook","uptime":"..."}
```

## Webhook vs Polling Tradeoffs

| Event Type | Webhook Latency | Polling Latency | Recommendation |
|---|---|---|---|
| `message_received` (inbound reply) | Real-time | 10 min | **Use webhook** — real-time is critical for responsiveness |
| `new_relation` (acceptance) | Up to 8h per Unipile docs | 5 min | **Use polling** — webhook too slow, poller is 96x faster |

**Always run polling as backup** even with webhooks active. Pollers catch what webhooks miss.

## Related Files

- `scripts/register_webhooks.py` — automated webhook re-registration
- `scripts/start_services.sh` — webhook server + tunnel lifecycle with auto-registration
- `scripts/webhook_server.py` — the actual standalone receiver
- `scripts/run_acceptance_detector.py` — polling alternative for acceptance detection
- `scripts/run_reply_monitor.py` — polling alternative for reply detection
