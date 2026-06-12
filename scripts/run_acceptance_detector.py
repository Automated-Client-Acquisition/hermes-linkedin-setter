#!/usr/bin/env python3
"""
LinkedIn Connection Acceptance Detector v3
Uses persistent state to avoid false positives from pre-existing connections.
Tracks which public_ids were already known relations before we ran.
New acceptances = public_ids in relations list that were NOT in the last check.
"""
import os
import sys
import json
import urllib.request
import urllib.parse
from datetime import datetime, timedelta

SCRIPT_DIR = os.environ.get('HERMES_HOME', '/root/.hermes/profiles/linkedin-setter') + '/scripts'
sys.path.insert(0, SCRIPT_DIR)

from unipile_client import Unipile, load_env
from generate_draft import generate_draft
from db_schema import advance_stage, update_lead, get_conn

# Telegram config
ENV_FILE = os.path.join(os.environ.get('HERMES_HOME', '/root/.hermes/profiles/linkedin-setter'), '.env')
if os.path.exists(ENV_FILE):
    for line in open(ENV_FILE).read().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip())

BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
CHAT_ID = os.environ.get('TELEGRAM_HOME_CHAT_ID', '')

def send_telegram(text, parse_mode='HTML'):
    if not BOT_TOKEN or not CHAT_ID:
        return False
    url = 'https://api.telegram.org/bot' + BOT_TOKEN + '/sendMessage'
    payload = {'chat_id': CHAT_ID, 'text': text, 'parse_mode': parse_mode}
    data = urllib.parse.urlencode(payload).encode()
    req = urllib.request.Request(url, data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read()).get('ok', False)
    except Exception:
        return False

ACCOUNTS = {
    'ULqyubVUQFijEEczkgMycQ': 'Cedric (FR)',
}

STATE_FILE = os.environ.get('HERMES_HOME', '/root/.hermes/profiles/linkedin-setter') + '/data/known_relations.json'


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {acc_id: {} for acc_id in ACCOUNTS}


def save_state(state):
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)


def get_pending_leads():
    conn = get_conn()
    c = conn.cursor()
    c.execute('''
        SELECT l.id, l.linkedin_url, l.full_name, c.id as conv_id, c.account_id, c.opener_variant
        FROM leads l JOIN conversations c ON l.id = c.lead_id
        WHERE c.stage = 0 AND c.status = 'active'
          AND c.account_id IS NOT NULL
          AND l.connected_at IS NOT NULL
    ''')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def extract_public_id(url):
    if not url:
        return None
    url = url.rstrip('/')
    if '/in/' in url:
        return url.split('/in/')[-1]
    return None


def fetch_all_relations(account_id):
    """Fetch ALL relations using pagination."""
    api = Unipile()
    all_items = []
    cursor = None
    while True:
        params = {'account_id': account_id, 'limit': '50'}
        if cursor:
            params['cursor'] = cursor
        res = api.request('GET', '/users/relations', params)
        if res.get('status') != 200:
            print(f"ERROR: {res.get('error')}")
            break
        data = res['data']
        items = data.get('items', [])
        all_items.extend(items)
        cursor = data.get('cursor')
        if not cursor or len(items) == 0:
            break
    return all_items


def check_acceptances():
    load_env()
    state = load_state()
    leads = get_pending_leads()

    if not leads:
        print("No pending leads at stage 0.")
        return 0

    # Build map: account_id -> {public_id -> lead}
    lead_map = {}
    for lead in leads:
        pub = extract_public_id(lead['linkedin_url'])
        if pub:
            lead.setdefault('_public_id', pub)
            acc = lead['account_id']
            if acc not in lead_map:
                lead_map[acc] = {}
            lead_map[acc][pub] = lead

    print(f"Monitoring {len(leads)} leads")
    accepted = 0
    drafts = 0

    for account_id, account_name in ACCOUNTS.items():
        relations = fetch_all_relations(account_id)
        print(f"[{account_name}] {len(relations)} total relations")

        # Extract current relation public_ids
        current_ids = set()
        for rel in relations:
            pub = rel.get('public_identifier', '')
            if pub:
                current_ids.add(pub)

        # Get known relations from previous run
        known_ids = set(state.get(account_id, {}).get('public_ids', []))

        # New acceptances = in current but not in known
        new_ids = current_ids - known_ids
        print(f"  New relations since last run: {len(new_ids)}")

        # Update state for next run
        state[account_id] = {
            'public_ids': list(current_ids),
            'count': len(current_ids),
            'updated_at': datetime.utcnow().isoformat(),
        }

        # Only advance leads we actually sent a request to
        acc_leads = lead_map.get(account_id, {})
        api = Unipile()
        for pub_id in new_ids:
            lead = acc_leads.get(pub_id)
            if lead and lead['conv_id']:
                # Verify the lead is actually FIRST_DEGREE before promoting
                verify_res = api.request('GET', f'/users/{pub_id}', {'account_id': account_id})
                verify_data = verify_res.get('data') or {}
                if verify_data.get('network_distance') != 'FIRST_DEGREE':
                    print(f"  SKIP: {lead['full_name']} is {verify_data.get('network_distance')} (not FIRST_DEGREE)")
                    continue
                advance_stage(lead['conv_id'], 1, 'Open')
                update_lead(lead['id'], connected_at=datetime.utcnow().isoformat())
                try:
                    msg_id, draft, _, _ = generate_draft(
                        lead_id=lead['id'], stage=1, variant=lead.get('opener_variant', 'A')
                    )
                    accepted += 1
                    drafts += 1
                    print(f"  ACCEPTED: {lead['full_name']} -> draft #{msg_id}")
                except Exception as e:
                    accepted += 1
                    print(f"  ACCEPTED: {lead['full_name']} (draft error: {e})")
    save_state(state)
    print(f"\nAccepted: {accepted} | Drafts queued: {drafts}")
    return accepted


if __name__ == '__main__':
    count = check_acceptances()
    print(f"Total: {count}")
