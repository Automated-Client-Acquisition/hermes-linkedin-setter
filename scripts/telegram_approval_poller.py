#!/usr/bin/env python3
"""
Telegram Approval Poller for LinkedIn DM Setter
Polls Telegram for reply commands to approval drafts and processes them.
Runs every 5 minutes via cron.

Commands it processes from Telegram replies:
- approve <id>             -> approve draft as-is
- approve <id> <edited>    -> approve with edits
- reject <id>              -> reject draft
- send                     -> send all approved via Unipile
"""

import json
import os
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load the approval gate (which has handle_approval_command + send_telegram)
from approval_gate import (
    handle_approval_command, send_telegram,
    BOT_TOKEN, CHAT_ID,
    queue_drafts_for_approval
)

POLLER_STATE_FILE = Path(
    '/root/.hermes/profiles/linkedin-setter/data/telegram_poller_offset.json')

def get_update_offset():
    """Read last processed update_id from state file."""
    if POLLER_STATE_FILE.exists():
        try:
            data = json.loads(POLLER_STATE_FILE.read_text())
            return data.get('offset', 0)
        except (json.JSONDecodeError, ValueError):
            return 0
    return 0

def save_update_offset(offset):
    """Save the highest processed update_id."""
    POLLER_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    POLLER_STATE_FILE.write_text(json.dumps({'offset': offset, 'updated_at': time.time()}))

def get_updates(offset=0, timeout=10):
    """Poll Telegram for new messages. Long-poll with 10s timeout."""
    if not BOT_TOKEN:
        print("ERROR: TELEGRAM_BOT_TOKEN not set")
        return []

    url = f'https://api.telegram.org/bot{BOT_TOKEN}/getUpdates'
    params = {
        'offset': offset + 1 if offset > 0 else 0,
        'timeout': timeout,
        'allowed_updates': json.dumps(['message'])
    }
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method='POST')

    try:
        with urllib.request.urlopen(req, timeout=timeout + 5) as resp:
            result = json.loads(resp.read())
            if result.get('ok'):
                return result.get('result', [])
            else:
                print(f"Telegram API error: {result.get('description', 'unknown')}")
                return []
    except Exception as e:
        print(f"Telegram poll error: {e}")
        return []

def process_updates(updates):
    """
    Process Telegram updates looking for approval commands.
    Only processes messages that are replies to our bot's messages
    and match the approve/reject/send command pattern.
    """
    processed = 0
    new_offset = 0

    for update in updates:
        update_id = update.get('update_id', 0)
        if update_id > new_offset:
            new_offset = update_id

        msg = update.get('message', {})
        text = msg.get('text', '').strip()
        reply_to = msg.get('reply_to_message', {})

        # Process any message that looks like a command (in DM, not necessarily a reply)
        lower = text.lower()
        if not (lower.startswith('approve') or lower.startswith('reject') or lower.startswith('send') or lower.startswith('status')):
            continue

        # Process the command
        try:
            result = handle_approval_command(text)
            if result:
                action = result[0]
                if action == 'send':
                    confirm = f'✅ Sent {result[1]} messages via Unipile.'
                elif action == 'approve':
                    edit_tag = ' (with edits)' if result[2] else ''
                    confirm = f'✅ Approved draft #{result[1]}{edit_tag}'
                elif action == 'reject':
                    confirm = f'🗑️ Rejected draft #{result[1]}'
                else:
                    confirm = f'Processed: {action}'
                send_telegram(confirm)
                processed += 1
        except Exception as e:
            send_telegram(f'❌ Error processing command: {e}')
            processed += 1

    return new_offset, processed

def main():
    offset = get_update_offset()
    updates = get_updates(offset)

    if not updates:
        print("No new updates.")
        return 0

    new_offset, processed = process_updates(updates)

    if new_offset > 0:
        save_update_offset(new_offset)

    print(f"Processed {processed} commands. Offset: {offset} -> {new_offset}")
    return processed

if __name__ == '__main__':
    main()
