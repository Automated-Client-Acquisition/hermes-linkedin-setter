#!/bin/bash
# Persistent services script — starts webhook server + cloudflare tunnel
# Auto-registers the tunnel URL with Unipile webhooks so they don't go stale.
#
set -e

SCRIPT_DIR="/root/.hermes/profiles/linkedin-setter/scripts"
LOG_DIR="/tmp/linkedin-setter-services"
mkdir -p "$LOG_DIR"

# 1. Webhook server
if ! pgrep -f "python3.*webhook_server.py" > /dev/null; then
    echo "[$(date)] Starting webhook server..."
    python3 "$SCRIPT_DIR/webhook_server.py" >> "$LOG_DIR/webhook_server.log" 2>&1 &
    echo "[$(date)] Webhook server PID: $!"
fi

# 2. Cloudflare tunnel — smart restart
# Kill any orphaned cloudflared NOT owned by this script
orphans=$(pgrep -f "cloudflared tunnel" 2>/dev/null | wc -l)
if [ "$orphans" -gt 1 ]; then
    echo "[$(date)] Warning: $orphans cloudflared instances running. Killing extras."
    # Keep the newest one
    pkill -f "cloudflared tunnel" 2>/dev/null || true
    sleep 2
fi

# Start cloudflared if not running
if ! pgrep -f "cloudflared tunnel" > /dev/null; then
    echo "[$(date)] Starting cloudflare tunnel..."
    /tmp/cloudflared tunnel --url http://localhost:8645 > "$LOG_DIR/cloudflared_new.log" 2>&1 &
    CLOUD_PID=$!
    echo "[$(date)] Cloudflared PID: $CLOUD_PID"

    # Wait for URL to appear in log (up to 30s)
    TUNNEL_URL=""
    for i in $(seq 1 30); do
        sleep 1
        TUNNEL_URL=$(grep -oP 'https://[a-z-]+\.trycloudflare\.com' "$LOG_DIR/cloudflared_new.log" 2>/dev/null | head -1)
        if [ -n "$TUNNEL_URL" ]; then
            break
        fi
    done

    if [ -n "$TUNNEL_URL" ]; then
        echo "[$(date)] Tunnel URL: $TUNNEL_URL"

        # Update Unipile webhooks with the new URL
        python3 "$SCRIPT_DIR/register_webhooks.py" "$TUNNEL_URL/webhooks/unipile-message" >> "$LOG_DIR/register_webhooks.log" 2>&1
        echo "[$(date)] Webhooks re-registered with $TUNNEL_URL"
    else
        echo "[$(date)] ERROR: Could not detect tunnel URL after 30s"
    fi
fi

echo "[$(date)] Services check complete"
