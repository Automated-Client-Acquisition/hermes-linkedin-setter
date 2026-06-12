#!/usr/bin/env python3
"""
ICP Analyzer & Scorer
Ranks all unsent leads by ICP fit, backfills missing scores.
Should be run after any lead import and before connection sending.
"""

import json
import sys
import os
import re
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_schema import get_conn, update_lead

# Decision-maker keywords
DECISION_KW = re.compile(r'\b(founder|ceo|cto|cfo|coo|owner|partner|'
                         r'managing director|head of|vp|vice president|'
                         r'director|president|principal|chief)\b', re.I)

# Outbound / GTM / AI keywords (matches updated LLM ICP criteria)
OUTBOUND_KW = re.compile(r'\b(outbound|cold email|sdr|lead gen|'
                         r'prospecting|pipeline|agency|consultancy|'
                         r'consulting|b2b|saas|growth|'
                         r'revenue|marketing|demand gen|gtm|'
                         r'sales development|go-to-market|'
                         r'ai|automation|machine learning|agents|'
                         r'workflow|tools|systems|efficiency|'
                         r'scaling|artificial intelligence)\b', re.I)

# Service business keywords
SERVICE_KW = re.compile(r'\b(agency|consultancy|consulting|services|saas|'
                        r'professional services|marketing agency|'
                        r'sales consulting|b2b services)\b', re.I)

# Pain signal keywords (from headline)
PAIN_KW = re.compile(r'\b(struggling|frustrated|expensive|cost|complexity|'
                     r'deliverability|tool sprawl|hiring|scaling|'
                     r'need more leads|pipeline|booked calls|'
                     r'fix|problem|solution|automate|optimize)\b', re.I)


def score_lead(headline, source=''):
    """
    Score a lead based on their LinkedIn headline/title.
    Returns (score, criteria_dict).
    Max score: 10 (3 + 3 + 2 + 2)
    """
    if not headline:
        return 0, {'no_headline': True}

    headline_lower = headline.lower()
    score = 0
    criteria = {}

    # Decision-maker (0-3)
    if DECISION_KW.search(headline_lower):
        score += 3
        criteria['decision_maker'] = True

    # Running outbound / GTM (0-3)
    if OUTBOUND_KW.search(headline_lower):
        score += 3
        criteria['running_outbound'] = True

    # Service business (0-2)
    if SERVICE_KW.search(headline_lower):
        score += 2
        criteria['service_business'] = True

    # Pain visible (0-2)
    if PAIN_KW.search(headline_lower):
        score += 2
        criteria['pain_visible'] = True

    return score, criteria


def backfill_missing_scores(commit=False):
    """
    Find all stage-0 leads with null/0 ICP score and re-score them.
    """
    conn = get_conn()
    c = conn.cursor()

    c.execute('''
        SELECT l.id, l.full_name, l.title, l.source, l.linkedin_url
        FROM leads l
        JOIN conversations c ON c.lead_id = l.id
        WHERE c.stage = 0 AND c.status = 'active'
        AND (l.icp_score IS NULL OR l.icp_score = 0)
    ''')

    leads = [dict(r) for r in c.fetchall()]
    conn.close()

    if not leads:
        print('No missing scores found. All leads scored.')
        return 0

    print(f'Found {len(leads)} leads with missing/scores.\n')

    updated = 0
    for lead in leads:
        headline = lead.get('title') or ''
        score, criteria = score_lead(headline, lead.get('source', ''))

        if commit and score > 0:
            update_lead(lead['id'],
                        icp_score=score,
                        icp_criteria_met=json.dumps(criteria))
            updated += 1
        elif commit:
            # Still update even if score is 0 (marks as analyzed)
            update_lead(lead['id'],
                        icp_score=0,
                        icp_criteria_met=json.dumps(criteria))
            updated += 1

        criteria_str = ', '.join(criteria.keys()) if criteria else 'none'
        print(f'  {lead["full_name"]:30s} -> Score {score} ({criteria_str})')

    print(f'\nUpdated: {updated} leads' if commit else '\nDRY RUN — pass --commit to write scores')
    return len(leads)


def show_ranking(limit=30):
    """
    Show the ranked queue of unsent leads by ICP score.
    """
    conn = get_conn()
    c = conn.cursor()

    c.execute('''
        SELECT l.full_name, l.title, l.icp_score, l.icp_criteria_met,
               l.linkedin_url, l.created_at
        FROM leads l
        JOIN conversations c ON c.lead_id = l.id
        WHERE c.stage = 0 AND c.status = 'active'
        AND l.connected_at IS NULL
        AND (l.icp_score IS NOT NULL AND l.icp_score > 0)
        ORDER BY l.icp_score DESC, l.created_at ASC
    ''')

    leads = [dict(r) for r in c.fetchall()]
    conn.close()

    print(f'\n=== RANKED QUEUE ({len(leads)} scored leads waiting) ===')
    print(f'Daily send budget: 20 connections\n')

    # Score distribution
    dist = {}
    for l in leads:
        s = l['icp_score']
        dist[s] = dist.get(s, 0) + 1

    print('Score distribution:')
    for s in sorted(dist.keys(), reverse=True):
        print(f'  Score {s}: {dist[s]} leads')
    print()

    def criteria_keys(raw):
        try:
            criteria = json.loads(raw or '{}')
        except (TypeError, json.JSONDecodeError):
            return 'invalid_criteria'
        if isinstance(criteria, dict):
            return ', '.join(str(k) for k in criteria.keys())
        if isinstance(criteria, list):
            return ', '.join(str(v) for v in criteria)
        if isinstance(criteria, str):
            return criteria
        return str(type(criteria).__name__)

    # Show top N
    print(f'Top {limit}:')
    for i, l in enumerate(leads[:limit], 1):
        keys = criteria_keys(l['icp_criteria_met'])
        print(f'  {i:>2}. Score {l["icp_score"]} | {l["full_name"]:30s} | [{keys}]')
        print(f'      {(l["title"] or "")[:70]}')

    # What tomorrow's send would look like
    print('\nNext send batch (top 20):')
    for i, l in enumerate(leads[:20], 1):
        keys = criteria_keys(l['icp_criteria_met'])
        print(f'  {i:>2}. Score {l["icp_score"]} | {l["full_name"]:30s} | [{keys}]')

    return len(leads)


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description='ICP Analyzer & Queue Ranker')
    p.add_argument('--commit', action='store_true',
                   help='Actually write backfilled scores to DB')
    p.add_argument('--rank', action='store_true',
                   help='Show ranked queue')
    p.add_argument('--limit', type=int, default=30,
                   help='Limit for rank display')
    args = p.parse_args()

    if args.rank:
        show_ranking(args.limit)
    else:
        backfill_missing_scores(commit=args.commit)
        show_ranking(args.limit)
