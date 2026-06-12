#!/usr/bin/env python3
"""
Standalone webhook receiver for Unipile new_message events.
Runs independently of the Hermes gateway so we don't need to restart it.
"""
import os
import sys
import json
import urllib.request
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from unipile_client import load_env
from db_schema import get_conn, get_conversation, advance_stage

# Also load profile .env for WEBHOOK_SECRET etc.
PROFILE_ENV = os.path.join(os.path.dirname(SCRIPT_DIR), '.env')
if os.path.exists(PROFILE_ENV):
    for line in open(PROFILE_ENV, encoding='utf-8', errors='ignore'):
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        if k not in os.environ:  # profile env takes lowest priority
            os.environ[k] = v

# Config
PORT = int(os.environ.get('UNIPILE_WEBHOOK_PORT', '8645'))
WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET', 'aca-webhook-secret-2026')


def send_telegram(text, parse_mode='HTML'):
    BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
    CHAT_ID = os.environ.get('TELEGRAM_HOME_CHAT_ID', '')
    if not BOT_TOKEN or not CHAT_ID:
        print(f"[webhook] Telegram not configured")
        return False
    url = 'https://api.telegram.org/bot' + BOT_TOKEN + '/sendMessage'
    payload = {'chat_id': CHAT_ID, 'text': text, 'parse_mode': parse_mode}
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(url, data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read()).get('ok', False)
    except Exception as e:
        print(f"[webhook] Telegram error: {e}")
        return False


def handle_new_relation(payload):
    """Process a new_relation webhook from Unipile (someone accepted our invite)."""
    event = payload.get('event', '')
    if event != 'new_relation':
        return

    user = payload.get('user', {})
    profile_url = user.get('profile_url', '')
    user_name = user.get('name', 'Unknown')

    print(f"[webhook] new_relation: {user_name} at {profile_url}")

    # Extract public_id
    public_id = ''
    if '/in/' in profile_url:
        public_id = profile_url.split('/in/')[-1].strip('/')

    if not public_id:
        print(f"[webhook] Could not extract public_id from {profile_url}")
        return

    # Find lead
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, full_name FROM leads WHERE linkedin_url LIKE ?", (f'%/in/{public_id}%',))
    row = c.fetchone()
    conn.close()

    if not row:
        print(f"[webhook] Lead not found for {public_id}")
        return

    lead_id = row['id']
    lead_name = row['full_name']

    # Get conversation
    conv = get_conversation(lead_id)
    if not conv:
        print(f"[webhook] No conversation for {lead_name}")
        return

    if conv['stage'] > 0:
        print(f"[webhook] {lead_name} already at stage {conv['stage']}")
        return

    # Advance to stage 1
    advance_stage(conv['id'], 1, 'Open')

    # Advanced to stage 1, generate draft
    from generate_draft import generate_draft
    try:
        msg_id, draft_text, _stage, _variant = generate_draft(lead_id, stage=1)
        send_telegram(
            f"<b>{lead_name} accepted</b> (webhook)\n\n"
            f"Draft <code>{msg_id}</code>:\n<i>{draft_text}</i>\n\n"
            f"Reply: approve {msg_id} | reject {msg_id}")
        print(f"[webhook] Acceptance processed for {lead_name}, draft {msg_id} queued")
    except Exception as e:
        send_telegram(f"<b>{lead_name} accepted</b> (webhook)\nDraft generation error: {str(e)[:100]}")


def handle_new_message(payload):
    """Process a new_message webhook from Unipile."""
    event = payload.get('event', '')
    if event != 'message_received':
        return

    # Determine if this is an inbound message (not from us)
    account_info = payload.get('account_info', {})
    sender = payload.get('sender', {})
    account_user_id = account_info.get('user_id', '')
    sender_provider_id = sender.get('attendee_provider_id', '')

    is_inbound = account_user_id != sender_provider_id
    if not is_inbound:
        print(f"[webhook] Outbound message from us -- ignoring")
        return

    msg_text = payload.get('message', '')
    chat_id = payload.get('chat_id', '')
    sender_name = sender.get('attendee_name', 'Unknown')
    sender_url = sender.get('attendee_profile_url', '')

    print(f"[webhook] Inbound from {sender_name}: {msg_text[:80]}")

    # Find lead by profile URL
    public_id = ''
    if '/in/' in sender_url:
        public_id = sender_url.split('/in/')[-1].strip('/')

    if not public_id:
        print(f"[webhook] Could not extract public_id from {sender_url}")
        return

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id, full_name FROM leads WHERE linkedin_url LIKE ?", (f'%/in/{public_id}%',))
    row = c.fetchone()
    conn.close()

    if not row:
        print(f"[webhook] Lead not found for {public_id}")
        return

    lead_id = row['id']
    lead_name = row['full_name']

    # Get conversation
    conv = get_conversation(lead_id)
    if not conv:
        print(f"[webhook] No conversation for {lead_name}")
        return

    current_stage = conv['stage']

    # Store the inbound message
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO messages (conversation_id, stage, direction, draft_text, status, sent_at)
        VALUES (?, ?, 'inbound', ?, 'sent', ?)
    """, (conv['id'], current_stage, msg_text, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()

    # Advance stage based on content
    new_stage = current_stage
    msg_lower = msg_text.lower()

    if current_stage == 0:
        new_stage = 1
    elif current_stage == 1 and len(msg_lower) > 20:
        new_stage = 2
    elif current_stage == 2 and any(w in msg_lower for w in ['focus', 'working on', 'trying', 'building', 'scaling']):
        new_stage = 3
    elif current_stage == 3 and any(w in msg_lower for w in ['struggle', 'problem', 'issue', 'challenge', 'hard', 'difficult', 'expensive', 'frustrating']):
        new_stage = 4
    elif current_stage == 4 and any(w in msg_lower for w in ['how', 'what', 'tell me', 'interested', 'curious', 'yes']):
        new_stage = 5
    elif current_stage == 5 and any(w in msg_lower for w in ['yes', 'sure', 'absolutely', 'definitely', 'worth', 'sounds good']):
        new_stage = 6
    elif current_stage == 6 and any(w in msg_lower for w in ["let's do it", 'book', 'schedule', 'when', 'calendar', 'yes']):
        new_stage = 7
    elif current_stage == 7 and any(w in msg_lower for w in ['tuesday', 'thursday', 'works', 'confirmed', 'booked']):
        new_stage = 8

    if new_stage > current_stage:
        stage_names = {0: 'Connect', 1: 'Open', 2: 'Filter Intent', 3: 'Diagnose', 4: 'Frame', 5: 'Qualify', 6: 'Earn the Right', 7: 'Book', 8: 'Nurture'}
        advance_stage(conv['id'], new_stage, stage_names.get(new_stage, 'Unknown'))
        print(f"[webhook] Advanced {lead_name} from stage {current_stage} to {new_stage}")

    # Notify on Telegram
    send_telegram(
        f"<b>New reply from {lead_name}</b>\n"
        f"Stage: {current_stage} {'-> ' + str(new_stage) if new_stage > current_stage else '(no change)'}\n"
        f"Message: <i>{msg_text[:200]}</i>\n\n"
        f"Run reply monitor to generate draft."
    )
    print(f"[webhook] Notified Telegram about reply from {lead_name}")


class WebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """Health check endpoint."""
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({
                'status': 'ok',
                'server': 'aca-webhook',
                'uptime': datetime.utcnow().isoformat()
            }).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path != '/webhooks/unipile-message':
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)

        # Verify Unipile-Auth header
        auth = self.headers.get('Unipile-Auth', '')
        if auth != WEBHOOK_SECRET:
            print(f"[webhook] Auth failed: got '{auth[:20]}...' expected '{WEBHOOK_SECRET[:20]}...'")
            self.send_response(401)
            self.end_headers()
            return

        try:
            payload = json.loads(body)
            event = payload.get('event', '')
            
            if event == 'new_relation':
                handle_new_relation(payload)
            elif event == 'message_received':
                handle_new_message(payload)
            else:
                print(f"[webhook] Unhandled event: {event}")
            
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"ok": true}')
        except Exception as e:
            print(f"[webhook] Error: {e}")
            self.send_response(200)  # Send 200 to prevent retries
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"ok": false}')

    def log_message(self, format, *args):
        print(f"[webhook] {self.address_string()} - {format % args}")


def run_server():
    load_env()
    server = HTTPServer(('0.0.0.0', PORT), WebhookHandler)
    print(f"[webhook] Listening on 0.0.0.0:{PORT} for Unipile webhooks")
    print(f"[webhook] Endpoint: POST http://<server>:{PORT}/webhooks/unipile-message")
    print(f"[webhook] Secret check enabled")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("[webhook] Shutting down")
        server.shutdown()


if __name__ == '__main__':
    run_server()
