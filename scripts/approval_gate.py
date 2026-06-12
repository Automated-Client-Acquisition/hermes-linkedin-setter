#!/usr/bin/env python3
"""
LinkedIn DM Setter -- Telegram Approval Gate + Unipile Sending
Sends draft messages to Cedric for approval, then sends via Unipile.
"""

import json
import sys
import os
import urllib.request
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_schema import get_pending_drafts, approve_message, mark_sent, get_conn, get_lead, get_conversation, update_lead

# Import Unipile client (also loads .env)
from unipile_client import Unipile, load_env

# Load env vars from profile .env
from pathlib import Path
ENV_FILE = Path(os.environ.get('HERMES_HOME', '/root/.hermes/profiles/linkedin-setter') + '/.env')
if ENV_FILE.exists():
    for line in ENV_FILE.read_text(errors='ignore').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip())

# Telegram config from env
BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
CHAT_ID = os.environ.get('TELEGRAM_HOME_CHAT_ID', '')

def send_telegram(text, parse_mode='HTML'):
    """Send a message to Cedric's Telegram."""
    if not BOT_TOKEN or not CHAT_ID:
        print("ERROR: TELEGRAM_BOT_TOKEN or TELEGRAM_HOME_CHAT_ID not set")
        return False

    url = 'https://api.telegram.org/bot' + BOT_TOKEN + '/sendMessage'
    payload = {
        'chat_id': CHAT_ID,
        'text': text,
        'parse_mode': parse_mode,  # Changed from 'disable_notification' to 'parse_mode' to avoid Telegram API 400 error on unknown param
    }
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(url, data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read())
            return result.get('ok', False)
    except Exception as e:
        print("Telegram error: " + str(e))
        return False

def get_recent_inbound(conversation_id, limit=2):
    """Fetch the most recent inbound messages for a conversation."""
    try:
        conn = get_conn()
        c = conn.cursor()
        c.execute('''
            SELECT draft_text, sent_at, created_at FROM messages
            WHERE conversation_id = ? AND direction = 'inbound' AND status = 'received'
            ORDER BY id DESC LIMIT ?
        ''', (conversation_id, limit))
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return list(reversed(rows))  # oldest first
    except Exception as e:
        print("Error fetching inbound for conv " + str(conversation_id) + ": " + str(e))
        return []

def format_draft_for_approval(draft):
    """Format a draft message for Telegram approval."""
    lead_name = draft.get('full_name', 'Unknown')
    company = draft.get('company', '')
    title = draft.get('title', '')
    stage = draft.get('stage', 0)
    draft_text = draft.get('draft_text', '')
    msg_id = draft.get('id', 0)
    lead_id = draft.get('lead_id')
    account_id = draft.get('account_id', '')

    status = 'CONNECTED' if stage >= 1 else 'NOT CONNECTED'

    # Resolve account name from shared throttle LIMITS
    try:
        from shared_throttle import LIMITS
        account_name = LIMITS.get(account_id, {}).get('name', account_id[:12])
    except:
        account_name = account_id[:12] if account_id else 'unknown'

    lines = [
        '<b>Draft #' + str(msg_id) + '</b>',
        '',
        '<b>Lead:</b> ' + lead_name,
        '<b>Title:</b> ' + str(title),
        '<b>Company:</b> ' + str(company),
        '<b>Stage:</b> ' + str(stage) + ' (' + status + ')',
        '<b>Sender:</b> ' + str(account_name),
        '',
    ]

    # Fetch and show recent replies for context (stages 2+ or any draft with history)
    if lead_id:
        from db_schema import get_conversation
        conv = get_conversation(lead_id)
        if conv:
            inbound_msgs = get_recent_inbound(conv['id'])
            if inbound_msgs:
                lines.append('<b>Their last reply:</b>')
                for im in inbound_msgs:
                    text = im.get('draft_text', '')
                    ts = im.get('sent_at') or im.get('created_at', '')
                    if ts:
                        try:
                            # Trim ISO timestamp to just date+hour
                            short_ts = ts[:16] if len(ts) >= 16 else ts
                        except:
                            short_ts = ts
                        lines.append('<i>[' + short_ts + '] ' + str(text) + '</i>')
                    else:
                        lines.append('<i>' + str(text) + '</i>')
                lines.append('')

    lines.append('<b>Draft:</b>')
    lines.append('<i>' + str(draft_text) + '</i>')
    lines.append('')
    lines.append('<b>Reply with:</b>')
    lines.append('- <code>approve ' + str(msg_id) + '</code> to send as-is')
    lines.append('- <code>approve ' + str(msg_id) + ' [edited text]</code> to edit and send')
    lines.append('- <code>reject ' + str(msg_id) + '</code> to discard')

    return chr(10).join(lines)

def queue_drafts_for_approval():
    """Send pending drafts to Cedric for approval.
    Each draft is sent once. After Telegram delivery, status changes to 'notified'
    so it won't be re-sent on subsequent cron runs."""
    drafts = get_pending_drafts()

    if not drafts:
        print("No pending drafts to approve.")
        return 0

    sent_count = 0
    for draft in drafts:
        if draft.get('status') == 'notified':
            continue  # Already sent to Telegram
        text = format_draft_for_approval(draft)
        if send_telegram(text):
            # Mark as notified so we don't re-send
            conn = get_conn()
            c = conn.cursor()
            c.execute("UPDATE messages SET status = 'notified' WHERE id = ?",
                      (draft['id'],))
            conn.commit()
            conn.close()
            sent_count += 1
            print("Notified Telegram about draft #" + str(draft['id']) + " for " + draft['full_name'])
        else:
            print("FAILED to notify Telegram about draft #" + str(draft['id']))

    print("Queued " + str(sent_count) + "/" + str(len(drafts)) + " drafts for approval.")
    return sent_count

def verify_1st_degree(api, account_id, public_id):
    """Check if public_id is a 1st-degree connection via profile lookup."""
    res = api.request('GET', '/users/' + urllib.parse.quote(public_id), {
        'account_id': account_id,
    })
    if res.get('status') != 200:
        return False, 'api_error'
    nd = res['data'].get('network_distance', '')
    return nd == 'FIRST_DEGREE', 'network_distance=' + str(nd)

def send_approved_via_unipile():
    """Send all approved (unsent) messages via Unipile.
    HARD RULE: only send if lead is verified 1st-degree connection.
    """
    from db_schema import get_approved_unsent

    approved = get_approved_unsent()
    if not approved:
        print("No approved messages to send.")
        return 0

    load_env()
    api = Unipile()
    sent_count = 0

    for msg in approved:
        lead_id = msg['lead_id']
        lead = get_lead(lead_id=lead_id)
        if not lead:
            print("Lead not found for message #" + str(msg['id']))
            continue

        conv = get_conversation(lead_id)
        if not conv:
            print("No conversation for " + lead['full_name'] + " -- skipping")
            continue

        if not conv.get('account_id'):
            print("No account bound for " + lead['full_name'] + " -- cannot send")
            continue

        bound_account_id = conv['account_id']
        linkedin_url = lead['linkedin_url']
        public_id = linkedin_url.split('/in/')[-1].strip('/')

        # CRITICAL: verify 1st-degree before every send
        is_connected, reason = verify_1st_degree(api, bound_account_id, public_id)
        if not is_connected:
            print("BLOCKED: " + lead['full_name'] + " is NOT a 1st-degree connection (reason: " + str(reason) + "). Cannot send DM.")
            continue

        # Get profile to find provider_id
        profile_res = api.request('GET', '/users/' + urllib.parse.quote(public_id), {
            'account_id': bound_account_id
        })

        if profile_res.get('status') != 200:
            print("Failed to get profile for " + public_id + ": " + str(profile_res.get('error')))
            continue

        provider_id = profile_res['data'].get('provider_id') or profile_res['data'].get('id')
        if not provider_id:
            print("No provider_id found for " + public_id)
            continue

        text = msg['approved_text'] or msg['draft_text']
        send_res = api.request('POST', '/chats', form={
            'account_id': bound_account_id,
            'text': text,
            'attendees_ids': provider_id,
        })

        if send_res.get('status') in (200, 201):
            mark_sent(msg['id'], text)
            update_lead(lead_id, last_contact_at=__import__('datetime').datetime.utcnow().isoformat())
            sent_count += 1
            print("Sent to " + lead['full_name'] + " (stage " + str(msg['stage']) + ")")
        else:
            print("Failed to send to " + lead['full_name'] + ": " + str(send_res.get('error')))

    print("Sent " + str(sent_count) + "/" + str(len(approved)) + " messages via Unipile.")
    return sent_count

def handle_approval_command(command_text):
    """
    Parse and handle an approval command from Telegram.
    
    Commands:
    - approve <id> -- approve draft as-is
    - approve <id> <edited text> -- approve with edits
    - reject <id> -- reject draft
    - send -- send all approved messages via Unipile
    """
    parts = command_text.strip().split(maxsplit=2)
    if not parts:
        return None
    
    action = parts[0].lower()
    
    if action == 'send':
        count = send_approved_via_unipile()
        return ('send', count, None)
    
    if len(parts) < 2:
        return None
    
    try:
        msg_id = int(parts[1])
    except ValueError:
        return None
    
    edited_text = parts[2] if len(parts) > 2 else None
    
    if action == 'approve':
        approve_message(msg_id, edited_text)
        return ('approve', msg_id, edited_text)
    elif action == 'reject':
        conn = get_conn()
        c = conn.cursor()
        c.execute("UPDATE messages SET status = 'rejected' WHERE id = ?", (msg_id,))
        conn.commit()
        conn.close()
        return ('reject', msg_id, None)
    
    return None

if __name__ == '__main__':
    if len(sys.argv) > 1:
        cmd = ' '.join(sys.argv[1:])
        result = handle_approval_command(cmd)
        if result:
            action = result[0]
            if action == 'send':
                print("Sent " + str(result[1]) + " messages via Unipile.")
            else:
                print("Processed: " + action + " message #" + str(result[1]))
        else:
            print("Invalid command: " + cmd)
    else:
        count = queue_drafts_for_approval()
        print("Queued " + str(count) + " drafts.")
