#!/bin/bash
# LinkedIn DM Setter — Persistent Services Watchdog
# Run by cron every 10 minutes (no_agent=true) to keep webhook + tunnel alive.
#
# Deploy: copy to ~/.hermes/scripts/start_services.sh
# Cron:   */10 * * * *  (hermes cronjob create --no_agent --script start_services.sh)

LOGDIR="${HERMES_HOME:-/root/.hermes/profiles/linkedin-setter}/data/services"
mkdir -p "$LOGDIR"

WEBHOOK_SCRIPT="${HERMES_HOME:-/root/.hermes/profiles/linkedin-setter}/scripts/webhook_server.py"

# 1. Webhook receiver (port 8645)
if ! pgrep -f "webhook_server.py" > /dev/null; then
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Starting webhook server..." >> "$LOGDIR/startup.log"
    python3 "$WEBHOOK_SCRIPT" >> "$LOGDIR/webhook.log" 2>&1 &
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Webhook PID: $!" >> "$LOGDIR/startup.log"
fi

# 2. Cloudflare tunnel (ephemeral — URL changes on restart!)
if ! pgrep -f "cloudflared tunnel" > /dev/null; then
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Starting cloudflare tunnel..." >> "$LOGDIR/startup.log"
    /tmp/cloudflared tunnel --url http://localhost:8645 >> "$LOGDIR/cloudflared.log" 2>&1 &
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] Cloudflared PID: $!" >> "$LOGDIR/startup.log"
fi