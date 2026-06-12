# Telegram Poller HTTP 409 Recovery

## Symptom

```
Telegram poll error: HTTP Error 409: Conflict
```

The poller exits early, processes 0 commands, and the offset file goes untouched.

## Cause

Telegram's Bot API allows only **one `getUpdates` long-poll connection per bot token at a time**. A previous poller instance (or a process that called `getUpdates` with `timeout > 0`) still has an open connection from Telegram's perspective, even though the local process may already be dead.

Common triggers:
- Previous cron job killed mid-long-poll (SIGKILL, OOM, container restart)
- Two cron instances overlap because the previous poll timeout hasn't expired
- Manual testing left a stale connection

## Recovery Procedure

### Step 1: Confirm no local stale process

```bash
ps aux | grep telegram_approval_poller | grep -v grep
```

If a process is found, `kill <PID>` it. If not, the connection is orphaned on Telegram's server side.

### Step 2: Attempt timeout=0 getUpdates (breaks stale connection)

Two methods — pick whichever is faster in your context:

**Method A: Terminal one-liner (fastest in cron context — used in production)**
```bash
cd /root/.hermes/profiles/linkedin-setter && source .env && python3 -c "
import json, urllib.request, urllib.parse
offset = json.load(open('data/telegram_poller_offset.json'))['offset'] + 1
token = '$TELEGRAM_BOT_TOKEN'
url = f'https://api.telegram.org/bot{token}/getUpdates'
params = {'offset': offset, 'timeout': 0, 'allowed_updates': json.dumps(['message'])}
data = urllib.parse.urlencode(params).encode()
req = urllib.request.Request(url, data=data, method='POST')
with urllib.request.urlopen(req, timeout=10) as r:
    result = json.loads(r.read())
print(f'Recovery: ok={result.get(\"ok\")}, updates={len(result.get(\"result\",[]))}')
"
```

This reads the current offset from the poller offset file, sources `TELEGRAM_BOT_TOKEN` from `.env`, and issues a `timeout=0` getUpdates to break the stale connection. Output should be `Recovery: ok=True, updates=0` when successful.

If this fails with a Python error: check that `$TELEGRAM_BOT_TOKEN` is exported in `.env` (run `source .env && echo $TELEGRAM_BOT_TOKEN | head -c 10` to verify). Run Method B as a fallback.

**Method B: Standalone Python script (more portable)**
```python
import json, urllib.request, urllib.parse

url = f'https://api.telegram.org/bot{BOT_TOKEN}/getUpdates'
# timeout=0 means "return immediately, no long poll"
params = {
    'offset': current_offset + 1,
    'timeout': 0,
    'allowed_updates': json.dumps(['message'])
}
data = urllib.parse.urlencode(params).encode()
req = urllib.request.Request(url, data=data, method='POST')
with urllib.request.urlopen(req, timeout=10) as resp:
    result = json.loads(resp.read())
```

The `timeout=0` parameter tells Telegram's server to close any previous long-poll connection for this bot token and return immediately. Subsequent calls with `timeout > 0` will work normally.

### Step 3: Verify recovery

```bash
cd /root/.hermes/profiles/linkedin-setter && \
PYTHONPATH=scripts python3 scripts/telegram_approval_poller.py
```

If Step 2 succeeded, the poller should now run without 409.

## Preventing Recurrence

### Option A: Auto-retry in the poller script (recommended)

In `get_updates()`, wrap the `urlopen` call and retry once with `timeout=0` on 409:

```python
def get_updates(offset=0, timeout=10):
    try:
        with urllib.request.urlopen(req, timeout=timeout + 5) as resp:
            ...
    except urllib.error.HTTPError as e:
        if e.code == 409:
            print("409 Conflict — stale connection detected, attempting timeout=0 recovery")
            params['timeout'] = 0
            retry_req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode(), method='POST')
            with urllib.request.urlopen(retry_req, timeout=5) as retry_resp:
                result = json.loads(retry_resp.read())
                if result.get('ok'):
                    print(f"Recovery succeeded ({len(result.get('result', []))} updates)")
                    return result.get('result', [])
                else:
                    print(f"Recovery failed: {result.get('description', 'unknown')}")
                    return []
        else:
            print(f"Telegram API error: {e}")
            return []
```

### Option B: Stale connection timeout

Telegram's server-side long-poll timeout is ~25-50 seconds. If the previous poller started with `timeout=10`, the stale connection resolves within ~30 seconds. A cron job with a gap longer than that won't trigger 409 under normal conditions.

If the cron interval is short (< 30s), increase it or implement Option A.

## Why `ps aux` Fails to Detect This

The stale connection is on **Telegram's server**, not your machine. The local process that initiated it is already dead. `ps aux` only shows running processes. Step 2 is the only reliable recovery.

## Primary Reference

`linkedin-setter/SKILL.md` > Startup Checklist > Step 3 (stale Telegram poller instances) — the risk is mentioned there but this reference documents the actual fix procedure.
