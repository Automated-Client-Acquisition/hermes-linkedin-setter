#!/usr/bin/env python3
"""Update Unipile webhooks to point to a new tunnel URL.

Usage: register_webhooks.py <webhook_url>

Reads credentials from sdr .env + profile .env.
Deletes all existing webhooks and creates new ones pointing to the given URL.
"""
import json
import os
import subprocess
import sys
import urllib.request

SDR_ENV = "/root/.hermes/profiles/sdr/.env"
PROFILE_ENV = "/root/.hermes/profiles/linkedin-setter/.env"


def load_env(path: str):
    with open(path, "rb") as f:
        for line in f.read().split(b"\n"):
            line = line.strip()
            if not line or line.startswith(b"#") or b"=" not in line:
                continue
            k, _, v = line.partition(b"=")
            os.environ[k.decode()] = v.decode()


def get_webhook_secret() -> str:
    """Read WEBHOOK_SECRET from the running webhook server's environ."""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "webhook_server.py"],
            capture_output=True, text=True, timeout=5
        )
        if result.stdout.strip():
            pid = result.stdout.strip().split("\n")[0]
            with open(f"/proc/{pid}/environ", "rb") as f:
                for chunk in f.read().split(b"\x00"):
                    if chunk.startswith(b"WEBHOOK_SECRET"):
                        return chunk.split(b"=", 1)[1].decode()
    except (FileNotFoundError, IndexError, subprocess.TimeoutExpired):
        pass
    # Fallback: from profile env
    return os.environ.get("WEBHOOK_SECRET", "aca-webhook-secret-2026")


def main():
    if len(sys.argv) < 2:
        print("Usage: register_webhooks.py <webhook_url>", file=sys.stderr)
        sys.exit(1)

    webhook_url = sys.argv[1]

    load_env(SDR_ENV)
    load_env(PROFILE_ENV)

    base = os.environ["UNIPILE_BASE_URL"].rstrip("/")
    key = os.environ["UNIPILE_API_KEY"]
    secret = get_webhook_secret()

    print(f"[register] Registering webhooks at {webhook_url}")
    print(f"[register] Using auth secret: {secret[:8]}...")

    # Get existing webhooks
    req = urllib.request.Request(f"{base}/webhooks", method="GET")
    req.add_header("X-API-KEY", key)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read())

    # Delete all existing
    for wh in data.get("items", []):
        wid = wh.get("id")
        name = wh.get("name", "unknown")
        dreq = urllib.request.Request(f"{base}/webhooks/{wid}", method="DELETE")
        dreq.add_header("X-API-KEY", key)
        with urllib.request.urlopen(dreq, timeout=15):
            print(f"[register] Deleted old webhook: {name} ({wid})")

    # Create new ones
    webhooks = [
        ("linkedin-setter-messaging", "messaging", ["message_received"]),
        ("linkedin-setter-users", "users", ["new_relation"]),
    ]

    for name, source, events in webhooks:
        payload = {
            "name": name,
            "source": source,
            "events": events,
            "request_url": webhook_url,
            "headers": [
                {"key": "Content-Type", "value": "application/json"},
                {"key": "Unipile-Auth", "value": secret},
            ],
            "format": "json",
        }
        req = urllib.request.Request(f"{base}/webhooks", method="POST")
        req.add_header("X-API-KEY", key)
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(payload).encode()
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read())
            wid = result.get("webhook_id", "?")
            print(f"[register] Created {name}: {wid}")

    print(f"[register] Done — {len(webhooks)} webhooks registered at {webhook_url}")


if __name__ == "__main__":
    main()
