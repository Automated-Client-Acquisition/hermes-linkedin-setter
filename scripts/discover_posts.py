#!/usr/bin/env python3
"""
LinkedIn Viral Post Discovery
Finds high-engagement posts from outbound/SDR/AI influencers.
Scrapes ALL commenters, batch LLM-scores them, only keeps A-class (9+).
"""

import json
import sys
import os
import re
import requests
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_schema import add_lead, get_lead, get_conn
from unipile_client import Unipile, load_env

# Influencer list file
from pathlib import Path
INFLUENCERS_FILE = Path(os.path.expanduser('~/.hermes/profiles/linkedin-setter/data/influencers.json'))

def load_influencers():
    """Load influencers from JSON file."""
    if INFLUENCERS_FILE.exists():
        try:
            return json.loads(INFLUENCERS_FILE.read_text())
        except:
            pass
    # Fallback
    return [
        {'name': 'Vanesa Ponce', 'public_id': 'vanesa-ponce-a5103a295', 'provider_id': None, 'topics': ['SDR', 'outbound', 'AI']},
        {'name': 'Cedric Seguela', 'public_id': 'cedric-seguela-18b61b226', 'provider_id': 'ACoAADiwRDsB2IXCLa4nD9agOf4A4NJsaqun2g0', 'topics': ['outbound', 'cold email', 'agency']},
    ]

INFLUENCERS = load_influencers()

# Keywords that signal viral posts worth scraping
VIRAL_KEYWORDS = [
    'outbound', 'cold email', 'sdr', 'sales development', 'lead generation',
    'pipeline', 'booked calls', 'agency', 'consultancy', 'b2b', 'saas',
    'prospecting', 'cold outreach', 'sales', 'growth', 'revenue',
    'apollo', 'clay', 'smartlead', 'instantly', 'heyreach',
    'ai', 'automation', 'gtm',
]

# Minimum engagement to qualify as viral
MIN_COMMENTS = 20
MIN_REACTIONS = 50

# LLM ICP scoring prompt — matches the one in llm_icp_scorer.py
ICP_PROMPT = """You are a lead scoring AI for a B2B client acquisition agency. Score each lead (0-10) based ONLY on their LinkedIn headline.

Criteria:
1. Decision maker (0-3): Founder, CEO, Director, VP, Head of, Owner, Principal, Partner
2. Relevant interest (0-3): EITHER outbound/GTM (outbound, pipeline, lead gen, GTM, growth, revenue, sales) OR AI/automation (AI, automation, agents, workflow, systems)
3. Service business (0-2): Agency, consultancy, professional services, SaaS
4. Pain visible (0-2): Mentions struggling, fixing, automating, scaling, cost

SCORING GUIDE:
- 9-10: Decision maker with both outbound AND AI/automation. A-class. Import.
- 7-8: Decision maker with either outbound OR AI/automation. Good but not A-class. Skip.
- 5-6: Decision maker without strong signal, or non-decision-maker with interest. Skip.
- 0-4: No match. Skip.

Given the limited send capacity, ONLY return leads with score 7+. Use score 10 for perfect matches.

Return a JSON array:
[{"score": 9, "criteria": {"decision_maker": true, "relevant_interest": true}, "reasoning": "short reason"}]"""


def get_influencer_posts(api, provider_id, limit=10):
    """Get recent posts from an influencer."""
    res = api.request('GET', '/users/' + provider_id + '/posts', {
        'account_id': api.account_id,
        'limit': str(limit),
    })
    if res.get('status') != 200:
        return []
    return res['data'].get('items', [])


def is_viral_post(post, min_comments=20, min_reactions=50):
    """Check if a post meets viral thresholds and is relevant."""
    comments = post.get('comment_counter', 0)
    reactions = post.get('reaction_counter', 0)
    text = (post.get('text') or '').lower()
    if comments < MIN_COMMENTS or reactions < MIN_REACTIONS:
        return False
    has_keyword = any(kw in text for kw in VIRAL_KEYWORDS)
    return has_keyword


def get_all_post_commenters(api, post_urn, max_commenters=None):
    """Get ALL commenters from a post via cursor pagination (no cap)."""
    all_items = []
    cursor = None
    while True:
        params = {
            'account_id': api.account_id,
            'limit': '50',
        }
        if cursor:
            params['cursor'] = cursor
        res = api.request('GET', '/posts/' + post_urn + '/comments', params)
        if res.get('status') != 200:
            break
        items = res['data'].get('items', [])
        all_items.extend(items)
        if max_commenters and len(all_items) >= max_commenters:
            break
        cursor = res['data'].get('cursor')
        if not cursor or len(items) == 0:
            break
    return all_items


def batch_llm_score_and_filter(candidates, batch_size=50):
    """Score all candidates via Deepseek LLM, return only A-class (score 9+)."""
    if not candidates:
        return []

    # Load API key
    api_key = os.environ.get('DEEPSEEK_API_KEY')
    if not api_key:
        from dotenv import load_dotenv
        env_path = os.environ.get('HERMES_HOME', '/root/.hermes/profiles/linkedin-setter') + '/.env'
        if os.path.exists(env_path):
            load_dotenv(env_path)
            api_key = os.environ.get('DEEPSEEK_API_KEY')
    if not api_key:
        print('  WARNING: No DEEPSEEK_API_KEY. Falling back to keyword scoring.')
        return fallback_score_and_filter(candidates)

    a_class = []
    for i in range(0, len(candidates), batch_size):
        batch = candidates[i:i + batch_size]
        leads_data = [{'name': c['name'], 'headline': c['headline']} for c in batch]

        try:
            resp = requests.post(
                'https://api.deepseek.com/chat/completions',
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json={
                    'model': 'deepseek-chat',
                    'messages': [
                        {'role': 'system', 'content': ICP_PROMPT},
                        {'role': 'user', 'content': json.dumps(leads_data)}
                    ],
                    'temperature': 0.1,
                    'max_tokens': 4096,
                },
                timeout=60,
            )
            resp.raise_for_status()
            content = resp.json()['choices'][0]['message']['content']

            # Strip code fences
            content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip())
            scores = json.loads(content)

            for cand, score_obj in zip(batch, scores):
                score = score_obj.get('score', 0)
                if score >= 9:
                    score_obj['criteria']['llm'] = True
                    cand['score'] = score
                    cand['criteria'] = json.dumps(score_obj['criteria'])
                    cand['reasoning'] = score_obj.get('reasoning', '')
                    a_class.append(cand)

        except Exception as e:
            print(f'  LLM batch failed: {e}. Falling back to keyword scoring for this batch.')
            fallback = fallback_score_and_filter(batch)
            a_class.extend(fallback)

    return a_class


def fallback_score_and_filter(candidates):
    """Keyword-based fallback scoring — only returns score 9+ (decision maker + outbound/AI)."""
    a_class = []
    DECISION_KW = re.compile(r'\b(founder|ceo|cto|cfo|coo|owner|partner|vp|vice president|director|president|principal|chief|head of)\b', re.I)
    INTEREST_KW = re.compile(r'\b(outbound|cold email|sdr|lead gen|pipeline|gtm|growth|revenue|sales|ai|automation|agents|machine learning)\b', re.I)

    for cand in candidates:
        headline = (cand.get('headline') or '').lower()
        is_decision = bool(DECISION_KW.search(headline))
        has_interest = bool(INTEREST_KW.search(headline))

        if is_decision and has_interest:
            cand['score'] = 9
            cand['criteria'] = json.dumps({'decision_maker': True, 'relevant_interest': True, 'keyword_fallback': True})
            cand['reasoning'] = 'Keyword match: decision maker + interest'
            a_class.append(cand)

    return a_class


def discover_viral_posts_and_commenters(max_posts=5):
    """
    Main discovery flow:
    1. Get recent posts from influencers
    2. Filter for viral posts
    3. Scrape ALL commenters (paginated, no cap)
    4. Batch LLM-score all new leads
    5. Only import A-class (score 9+) — tight send budget
    """
    load_env()
    api = Unipile()

    total_added = 0
    total_skipped = 0
    viral_posts_found = []
    candidates = []

    for influencer in INFLUENCERS:
        provider_id = influencer.get('provider_id')
        if not provider_id:
            prof_res = api.request('GET', '/users/' + influencer['public_id'], {
                'account_id': api.account_id
            })
            if prof_res.get('status') == 200:
                provider_id = prof_res['data'].get('provider_id')
                influencer['provider_id'] = provider_id
            else:
                print('Could not resolve provider_id for ' + influencer['name'])
                continue

        posts = get_influencer_posts(api, provider_id, limit=max_posts)
        print(influencer['name'] + ': ' + str(len(posts)) + ' posts fetched')

        for post in posts:
            if not is_viral_post(post):
                continue

            post_text = post.get('text') or ''
            comments = post.get('comment_counter', 0)
            reactions = post.get('reaction_counter', 0)
            post_urn = post.get('social_id') or post.get('post_urn')

            print('  VIRAL: ' + (post_text[:120] + '...' if len(post_text) > 120 else post_text))
            print('  Comments: ' + str(comments) + ' | Reactions: ' + str(reactions))

            viral_posts_found.append({
                'influencer': influencer['name'],
                'text': post_text,
                'urn': post_urn,
                'comments': comments,
                'reactions': reactions,
            })

            # Get ALL commenters via pagination (no cap)
            commenters = get_all_post_commenters(api, post_urn)
            print('  Commenters: ' + str(len(commenters)))

            for commenter in commenters:
                details = commenter.get('author_details', {})
                public_id = details.get('profile_url', '').split('/in/')[-1] if '/in/' in details.get('profile_url', '') else ''

                if not public_id:
                    total_skipped += 1
                    continue

                linkedin_url = 'https://linkedin.com/in/' + public_id
                existing = get_lead(linkedin_url=linkedin_url)
                if existing:
                    total_skipped += 1
                    continue

                name = commenter.get('author') or details.get('name') or ''
                if not name:
                    total_skipped += 1
                    continue

                # Build hook
                raw_text = (post.get('text') or '').strip()
                if raw_text and raw_text[0].isupper() and any(raw_text.startswith(p) for p in ('I ', 'We ', 'He ', 'She ', 'They ', 'Here', 'This', 'That', 'The ')):
                    hook = "saw you on " + influencer['name'] + "'s post: " + raw_text
                else:
                    hook = "saw you on " + influencer['name'] + "'s post about " + raw_text

                candidates.append({
                    'name': name,
                    'headline': details.get('headline', ''),
                    'linkedin_url': linkedin_url,
                    'hook': hook,
                    'post_urn': post_urn,
                })
                total_skipped += 1  # Will be corrected when actually added

    # Batch LLM-score all candidates, only keep A-class (score 9+)
    if candidates:
        print(f'\nBatch LLM-scoring {len(candidates)} new leads...')
        a_class = batch_llm_score_and_filter(candidates)
        print(f'A-class leads: {len(a_class)}/{len(candidates)}')

        for lead in a_class:
            lead_id = add_lead(
                linkedin_url=lead['linkedin_url'],
                full_name=lead['name'],
                title=lead['headline'],
                icp_score=lead['score'],
                icp_criteria_met=lead['criteria'],
                personalization_hook=lead['hook'],
                source='viral_post',
                source_detail=lead['post_urn'],
            )
            total_added += 1
            total_skipped -= 1
            print(f'  Added (A): {lead["name"]} (score {lead["score"]}) | {lead["reasoning"]}')

    print()
    print('Discovery complete:')
    print('  Viral posts found: ' + str(len(viral_posts_found)))
    print('  Leads added (A-class): ' + str(total_added))
    print('  Skipped (existing/low-score): ' + str(total_skipped))

    return viral_posts_found, total_added


if __name__ == '__main__':
    posts, added = discover_viral_posts_and_commenters(max_posts=5)
