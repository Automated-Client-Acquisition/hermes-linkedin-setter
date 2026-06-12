#!/usr/bin/env python3
"""
LLM ICP Scorer
Uses deepseek v4 flash to analyze LinkedIn headlines against ICP criteria.
Catches nuance that keyword matching misses.

Batch-scored leads get (score, criteria, reasoning) in the DB.
Unscored leads get analyzed; already LLM-scored leads are skipped.
"""

import json
import sys
import os
import re
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_schema import get_conn, update_lead

# ICP criteria definition — sent to the LLM with every batch
ICP_PROMPT = """You are a lead scoring AI for a B2B client acquisition agency that books meetings for B2B service businesses.

Score each lead (0-10) based on their LinkedIn headline AND location. Use these criteria:

1. Decision maker (0-3): Founder, CEO, Director, VP, Head of, Owner, Principal, Partner
2. Relevant interest (0-3): EITHER running outbound/GTM (outbound, cold email, SDR, pipeline, lead gen, prospecting, demand gen, GTM, growth, revenue, sales development) OR AI/automation (AI, automation, machine learning, agents, workflow, tools, systems, efficiency, scaling through tech)
3. Service business (0-2): Agency, consultancy, professional services, B2B services, marketing agency, SaaS
4. Pain/explicit need (0-2): Mentions struggling, frustration, fixing, automating, optimizing, scaling, cost, deliverability

LOCATION RULE (MANDATORY):
- If location is a developing country (most of Africa, Latin America, South Asia excluding India, Southeast Asia), set score = 0 immediately. Do not score them.
- EXCEPTION: India is always allowed.
- EXCEPTION: Major tech hubs (Singapore, Dubai, Bangalore) are allowed.
- If location is empty/null, score normally based on headline alone.
- If location is a major economy (US, UK, Canada, Australia, NZ, most of Western Europe), score normally.

SCORING GUIDE:
- 9-10: Decision maker with both outbound AND AI/automation in their headline. Perfect.
- 7-8: Decision maker with EITHER outbound OR AI/automation. Strong.
- 5-6: Decision maker without strong outbound/AI signal, or non-decision-maker with strong relevant interest. Moderate.
- 3-4: Weak role match, weak interest signal.
- 0-2: No match. Skip.

Return ONLY a JSON array. One object per lead, same order as input:
[
  {"score": 8, "criteria": {"decision_maker": true, "relevant_interest": true, "service_business": true}, "reasoning": "Founder of an AI agency"},
  ...
]"""


def get_unscored_leads(limit=200):
    """Get leads that haven't been LLM-scored yet (stage 0, no llm_score in DB).

    We track LLM-scored via icp_criteria_met containing an 'llm' key,
    OR by checking if icp_score was set by the LLM scorer.
    """
    conn = get_conn()
    c = conn.cursor()

    # Check if we have an llm_scored column — if not, use a heuristic:
    # leads where icp_criteria_met doesn't contain 'llm' marker
    c.execute('''
        SELECT l.id, l.full_name, l.title, l.icp_score, l.icp_criteria_met,
               l.linkedin_url, l.location, l.source, l.created_at
        FROM leads l
        JOIN conversations c ON c.lead_id = l.id
        WHERE c.stage = 0 AND c.status = 'active'
        AND l.connected_at IS NULL
        AND (l.icp_criteria_met IS NULL
             OR l.icp_criteria_met = '{}'
             OR l.icp_criteria_met NOT LIKE '%"llm"%')
        ORDER BY l.created_at ASC
        LIMIT ?
    ''', (limit,))

    leads = [dict(r) for r in c.fetchall()]
    conn.close()
    return leads


def llm_score_batch(leads):
    """Send a batch of leads to deepseek v4 flash for scoring."""
    if not leads:
        return []

    # Build the batch payload
    leads_data = []
    for l in leads:
        entry = {
            'id': l['id'],
            'name': l['full_name'],
            'headline': l.get('title') or '',
            'location': l.get('location') or '',
            'source': l.get('source') or '',
        }
        leads_data.append(entry)

    # Build the user message
    user_msg = 'Score these leads:\n' + json.dumps(leads_data, indent=2)

    # Call the LLM
    # Load API key — try Deepseek first (cheapest), then OpenAI, then .env
    api_key = os.environ.get('DEEPSEEK_API_KEY')
    base_url = 'https://api.deepseek.com'
    model = 'deepseek-chat'

    if not api_key:
        api_key = os.environ.get('OPENAI_API_KEY')
        base_url = 'https://api.openai.com/v1'
        model = 'gpt-4o-mini'

    if not api_key:
        env_path = os.environ.get('HERMES_HOME', '/root/.hermes/profiles/linkedin-setter') + '/.env'
        if os.path.exists(env_path):
            try:
                from dotenv import load_dotenv
                load_dotenv(env_path)
                api_key = os.environ.get('DEEPSEEK_API_KEY')
                if api_key:
                    base_url = 'https://api.deepseek.com'
                    model = 'deepseek-chat'
                else:
                    api_key = os.environ.get('OPENAI_API_KEY')
                    base_url = 'https://api.openai.com/v1'
                    model = 'gpt-4o-mini'
            except ImportError:
                pass

    if not api_key:
        print('ERROR: No API key found. Set DEEPSEEK_API_KEY or OPENAI_API_KEY in .env')
        sys.exit(1)

    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
    }

    payload = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': ICP_PROMPT},
            {'role': 'user', 'content': user_msg},
        ],
        'temperature': 0.1,
        'max_tokens': 4096,
    }

    try:
        resp = requests.post(
            f'{base_url}/chat/completions',
            headers=headers,
            json=payload,
            timeout=60,
        )
        resp.raise_for_status()
        result = resp.json()

        content = result['choices'][0]['message']['content']

        # Parse JSON from the response (handle markdown code fences)
        content = content.strip()
        if content.startswith('```'):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)

        scored = json.loads(content)
        return scored

    except Exception as e:
        print(f'ERROR calling LLM: {e}')
        # Return empty scores to avoid crashing the whole batch
        return [{'score': 0, 'criteria': {}, 'reasoning': f'llm_error: {e}'} for _ in leads]


def save_scores(leads, scores):
    """Write LLM scores back to the DB."""
    if len(leads) != len(scores):
        print(f'WARNING: lead count ({len(leads)}) != score count ({len(scores)})')
        return 0

    updated = 0
    for lead, score_obj in zip(leads, scores):
        score = score_obj.get('score', 0)
        criteria = score_obj.get('criteria', {})
        reasoning = score_obj.get('reasoning', '')

        # Add LLM marker so we know this was LLM-scored
        criteria['llm'] = True
        if reasoning:
            criteria['reasoning'] = reasoning

        update_lead(lead['id'],
                    icp_score=score,
                    icp_criteria_met=json.dumps(criteria))
        updated += 1

    return updated


def run_llm_scorer(batch_size=20, max_batches=None):
    """Main: fetch unscored leads, batch-scored them via LLM, save results."""
    all_leads = get_unscored_leads(limit=500)

    if not all_leads:
        print('No unscored leads found. All leads have LLM scores.')
        return 0

    total = len(all_leads)
    print(f'Found {total} leads needing LLM scoring.')

    # Process in batches
    total_updated = 0
    batches_processed = 0

    for i in range(0, total, batch_size):
        if max_batches is not None and batches_processed >= max_batches:
            print(f'Reached max batches ({max_batches}). Stopping.')
            break

        batch = all_leads[i:i + batch_size]
        batch_num = (i // batch_size) + 1
        print(f'\nBatch {batch_num}: {len(batch)} leads...')

        scores = llm_score_batch(batch)
        if not scores:
            print(f'  Batch {batch_num} failed. Skipping.')
            continue

        updated = save_scores(batch, scores)
        total_updated += updated
        batches_processed += 1

        # Show results
        for lead, score_obj in zip(batch, scores):
            score = score_obj.get('score', 0)
            reasoning = score_obj.get('reasoning', '')
            print(f'  {lead["full_name"]:30s} -> Score {score} | {reasoning[:60]}')

    print(f'\nLLM scorer done. Updated {total_updated} leads.')
    return total_updated


def show_llm_comparison(limit=10):
    """Compare keyword score vs LLM score to find discrepancies."""
    conn = get_conn()
    c = conn.cursor()

    c.execute('''
        SELECT l.id, l.full_name, l.title, l.icp_score, l.icp_criteria_met,
               l.source, l.created_at
        FROM leads l
        JOIN conversations c ON c.lead_id = l.id
        WHERE c.stage = 0 AND c.status = 'active'
        AND l.connected_at IS NULL
        AND l.icp_criteria_met IS NOT NULL
        AND l.icp_criteria_met LIKE '%\"llm\"%'
        ORDER BY l.icp_score DESC, l.created_at ASC
        LIMIT ?
    ''', (limit,))

    print(f'\nTop {limit} LLM-scored leads:')
    for r in c.fetchall():
        criteria = json.loads(r['icp_criteria_met'] or '{}')
        reasoning = criteria.pop('reasoning', '')
        print(f'  Score {r["icp_score"]} | {r["full_name"]:30s} | {reasoning[:70]}')
    conn.close()


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description='LLM ICP Scorer')
    p.add_argument('--batch-size', type=int, default=20, help='Leads per LLM call')
    p.add_argument('--max-batches', type=int, default=None, help='Max API calls')
    p.add_argument('--show', action='store_true', help='Show top LLM-scored leads')
    p.add_argument('--commit', action='store_true', default=True,
                   help='Write scores to DB (default: true)')
    args = p.parse_args()

    if args.show:
        show_llm_comparison()
    else:
        run_llm_scorer(batch_size=args.batch_size, max_batches=args.max_batches)
        show_llm_comparison(limit=20)
