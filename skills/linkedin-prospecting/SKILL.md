---
name: linkedin-prospecting
description: "Lead sourcing, ICP scoring, and profile research for LinkedIn DM Setter."
version: 1.4.0
platform: linux
metadata:
  hermes:
    tags: [linkedin, prospecting, icp, leads]
---

# LinkedIn Prospecting

## Target Audience

The ICP is **GTM engineers and growth operators** — technical builders who design, build, and run outbound systems. Not traditional salespeople. They care about efficiency, automation, buying signals, and stack consolidation.

**Key signals:**
- Title contains: GTM Engineer, Growth Operator, Revenue Operator, Founder, CEO, Head of Growth, Director of Revenue, etc.
- Interests: Clay, Apollo, Smartlead, HeyReach, Instantly, outbound systems, AI agents, signal-based outreach, pipeline automation
- Content they engage with: Vanesa Ponce, Dave Gerhardt, John Barrows, Liam Ottley, Mark Roberge — posts about outbound, ABM, SDR stacks, AI automation

**Anti-signals (not ICP):**
- Traditional enterprise sales roles (AE, AM, CSM) with no GTM/system-building focus
- Low-level roles (SDR/BDR without builder angle)
- Non-technical/operations that don't touch outbound systems

## Target Audience

The ICP is **GTM engineers and growth operators** — technical builders who design, build, and run outbound systems. Not traditional salespeople. They care about efficiency, automation, buying signals, and stack consolidation.

**Key signals:**
- Title contains: GTM Engineer, Growth Operator, Revenue Operator, Founder, CEO, Head of Growth, Director of Revenue, etc.
- Interests: Clay, Apollo, Smartlead, HeyReach, Instantly, outbound systems, AI agents, signal-based outreach, pipeline automation
- Content they engage with: Vanesa Ponce, Dave Gerhardt, John Barrows, Liam Ottley, Mark Roberge — posts about outbound, ABM, SDR stacks, AI automation

**Anti-signals (not ICP):**
- Traditional enterprise sales roles (AE, AM, CSM) with no GTM/system-building focus
- Low-level roles (SDR/BDR without builder angle)
- Non-technical/operations that don't touch outbound systems

### Source 2: Cedric's Post Engagers
- Monitor Cedric's LinkedIn posts for commenters and likers
- These are warm -- they already know ACA exists
- Prioritize commenters over likers

### Source 3: Competitor Post Engagers
- Monitor posts from: Smartlead, Apollo, Clay, HeyReach, Instantly
- Look for people complaining about cost, complexity, deliverability
- These have active pain and are looking for solutions

## ICP Scoring (0-10)

**PRIMARY: LLM-based scoring** via `scripts/llm_icp_scorer.py` (deepseek-chat API).
**FALLBACK: Keyword regex** via `scripts/icp_analyzer.py`.

| Criterion | Max | What it catches |
|-----------|-----|-----------------|
| Decision maker | 3 | Founder, CEO, Director, VP, Head of, Owner, Principal, Partner, Chief |
| Relevant interest | 3 | **EITHER** outbound/GTM OR AI/automation — not just outbound |
| Service business | 2 | Agency, consultancy, professional services, B2B services, SaaS |
| Pain/explicit need | 2 | Fixing, automating, scaling, deliverability, cost |
| Location | -2 to 0 | Penalty for developing countries (except India) |

### Location Filter (Mandatory)

**Rule:** No developing countries except India. Blocked countries:

Africa: Nigeria, Kenya, Ghana, South Africa, Egypt, Morocco  
South Asia (excl. India): Pakistan, Bangladesh, Sri Lanka, Nepal  
Southeast Asia: Vietnam, Philippines, Indonesia, Thailand, Myanmar  
Latin America: Brazil, Mexico, Colombia, Argentina, Peru, Chile  

**Exceptions:** India always allowed. Major tech hubs (Singapore, Dubai, Bangalore) allowed.

**How location gets captured:** The Unipile comment API does NOT return location. Location is captured when the connection sender fetches the full profile (`GET /users/{public_id}`) before sending a connection request. The profile response includes a `location` field which is stored to `leads.location`.

**Where blocking happens:** Three layers:
1. Connection sender (`send_connections.py`) — captures location from profile fetch, checks against blocklist, sets `disqualify_reason = 'location: {country}'` if blocked
2. ICP scorer prompt (`llm_icp_scorer.py`) — includes a LOCATION RULE: if location is populated and it's a blocked country (not India), score = 0
3. DB query (`get_leads_at_stage0`) — excludes leads with `disqualify_reason LIKE 'location:%'`

**Backfill (June 11, 2026):** All 483 existing leads were backfilled via `GET /users/{public_id}` for location. Result: 437 populated, 46 blocked. Script: `backfill_location.py` (since deleted — pattern is documented here for reuse).

Score guide:
- **9-10**: Decision maker with both outbound AND AI/automation. Perfect.
- **7-8**: Decision maker with EITHER outbound OR AI/automation. Strong.
- **5-6**: Decision maker (weak other signal) or non-DM with strong relevant interest. Moderate.
- **3-4**: Weak role + weak signal.
- **0-2**: No match. Skip, or location-disqualified.

### Location Filter (Mandatory)

**Rule:** No developing / "third world" countries except India.

- Location data is NOT available from the comment API (Unipile commenter API doesn't return location). It IS available from the user profile endpoint (`GET /users/{public_id}`).
- **Where location gets captured:** The connection sender (`send_connections.py`) fetches the full profile before sending a connection request. It captures `location` from the profile response and stores it in `leads.location`.
- **Where blocking happens:** Immediately after location is captured, the connection sender checks a blocklist. If the lead is in a blocked country (and not India), it sets `disqualify_reason = 'location: {country}'` and skips them.
- **The ICP prompt** (`llm_icp_scorer.py`) also includes a LOCATION RULE: if location is populated and it's a developing country (except India), score = 0. This catches leads that already have location when scored.

**Blocked countries** (in `send_connections.py`):
- Africa: Nigeria, Kenya, Ghana, South Africa, Egypt, Morocco
- South Asia (excluding India): Pakistan, Bangladesh, Sri Lanka, Nepal
- Southeast Asia: Vietnam, Philippines, Indonesia, Thailand, Myanmar
- Latin America: Brazil, Mexico, Colombia, Argentina, Peru, Chile

**Exceptions:** India is always allowed. Major tech hubs (Singapore, Dubai, Bangalore) are also allowed.

**For leads discovered via viral posts:** Location is NOT available at discovery time (comment API). Location gets captured later when the connection sender fetches their profile for the connection request. If the lead is in a blocked country, they get disqualified at that point.

**Existing leads without location (483 as of June 11):** They'll get location populated naturally as the connection sender works through the queue. Each profile fetch captures location. Leads from blocked countries get skipped on that first profile fetch.

**Score is used for prioritization AND filtering.** Connection sender threshold is `icp_score >= 5`. Leads below 5 are never sent to.

**A-class filter for approval:** Only leads with `icp_score >= 9` generate a draft that reaches Cedric for approval. Score 5-8 leads generate a draft that is immediately auto-rejected (status='rejected') — Cedric never sees them. This is enforced at two layers:
- `db_schema.get_pending_drafts()` filters by `icp_score >= 9`
- `run_acceptance_detector.py` checks score before advancing: if score < 9, the draft is generated for thread continuity then set to 'rejected' silently

**Cedric's rule:** "If they're not A class leads, I don't give a fuck." Only 9-10s deserve his attention for approval. The rest are auto-skipped.
- Scrapes ALL commenters from high-engagement posts by target influencers
- Batch LLM-scores via Deepseek API at discovery time
- **Only imports A-class leads (score 9+)** — the 20/day send cap means every connection must count
- Runs 2x/day (06:00, 16:00), 10 posts per run
- Influencer list: Vanesa Ponce, Cedric Seguela (extensible via `data/influencers.json`)

### Source 2: Sales Navigator Exports (Manual)
- B2B founders, revenue operators, sales leaders
- Filter by: industry, company size, title, geography
- Focus on: agencies, consultancies, SaaS, professional services
- Must be manually imported and then run through the LLM scorer

### Source 3: Cedric's Post Engagers
- Monitor Cedric's LinkedIn posts for commenters and likers
- These are warm -- they already know ACA exists
- Prioritize commenters over likers

### Source 4: Competitor Post Engagers
- Monitor posts from: Smartlead, Apollo, Clay, HeyReach, Instantly
- Look for people complaining about cost, complexity, deliverability
- These have active pain and are looking for solutions

See `references/llm-icp-scoring.md` for full details: API auth, batch sizing, cost, cron schedule, and the ICP prompt sent to the LLM.

## Profile Research

Before drafting any message, research:
1. Recent posts (last 30 days) -- find personalization hooks
2. Company description -- understand their business
3. Role and tenure -- validate decision-maker status
4. Activity patterns -- when they're active, what they engage with
5. Mutual connections -- if any, note (don't fabricate)

### Multi-Account Lead Sourcing

The viral post discovery script (`discover_posts.py`) currently sources leads from ONLY the default account (Cedric FR). This misses leads from the second account's network.

**Fix pattern** — iterate both accounts when fetching posts and commenters:

```python
ACCOUNTS = {
    'ULqyubVUQFijEEczkgMycQ': 'Cedric (FR)',
    'O1XcMLVeREiMULFu1zzaRQ': 'Cedric (US)',
}

for account_id, account_name in ACCOUNTS.items():
    # Fetch posts from this account's feed
    for influencer in INFLUENCERS:
        posts = api.request('GET', f'/users/{provider_id}/posts', {
            'account_id': account_id,
            'limit': str(max_posts),
        })
        # ... process posts and commenters as before
```

**Account-vs-influencer consideration:** The `account_id` determines WHICH LinkedIn profile's feed you're viewing, not WHO you're viewing. Both accounts see the same public posts from the same influencers. The value in dual-account sourcing is that each account may return different pagination results or different subsets of comments (LinkedIn personalizes content per profile). Running both doubles coverage of viral post commenters.

**Deduplication:** The script already deduplicates by `linkedin_url` before inserting, so cross-account overlap is handled.

See `linkedin-gtm-os` skill (> Multi-Account Architecture) for the full pattern reference and which other scripts support both accounts.

### Viral Post Comment Discovery: Batch LLM-Score, Only Import A-Class

**The constraint:** Only 20 connection requests/day/account. Every send must go to the best possible lead. Sending to a score-5 lead when a score-9 is available wastes a slot.

**Pattern: collect commenters → batch LLM-score → only import score 9+ (A-class):**

The discovery script (`discover_posts.py`) now:
1. Scrapes ALL commenters via cursor-based pagination (no cap)
2. Collects them into a `candidates` list (name, headline, linkedin_url, hook)
3. Sends the full batch to Deepseek (`deepseek-chat`) for scoring (50 per API call)
4. Only calls `add_lead()` for candidates the LLM scored 9+

```python
candidates = []

for commenter in all_commenters:
    # ... dedup checks ...
    candidates.append({
        'name': name,
        'headline': details.get('headline', ''),
        'linkedin_url': linkedin_url,
        'hook': hook,
        'post_urn': post_urn,
    })

# Batch LLM-score, only keep A-class
if candidates:
    a_class = batch_llm_score_and_filter(candidates)
    for lead in a_class:
        add_lead(linkedin_url=lead['linkedin_url'], ...)
```

**Fallback:** If the Deepseek API is unavailable (auth error, network failure), the function falls back to keyword-based scoring (`fallback_score_and_filter()`) which checks for decision_maker + interest keywords. This is conservative — it only returns obvious matches, not the full A-class set.

**Anti-pattern: the old "enroll all" approach.** Previous versions added every commenter to the DB regardless of score, then filtered later in the connection sender. This filled the DB with 200+ low-quality leads that consumed DB space, inspection attention, and cron time. With 20 sends/day, queue depth beyond 50 is surplus. Only import what you intend to send to.

**Cedric's rationale:** "If they're not A class leads, I don't give a fuck." — June 9, 2026. The 20/day cap makes every send slot precious. Don't waste them on moderate-fit leads when A-class is available.

**Profile fetch at comment time vs connection time.** Fetching full profile (`GET /users/{public_id}`) per commenter is too slow: 1 API call × 200+ commenters = minutes. The `author_details.headline` from the comment API is already the full headline text (verified in production — not truncated). The profile is fetched later during connection sending (the connection sender already calls `GET /users/{public_id}` to get the `provider_id`).

**Dead code note:** `fetch_profile()` was added to `discover_posts.py` then removed for performance. Keep it importable for one-off verification but don't call it in the main loop.

## Unipile Commenter API — Data Structure Quirks

The `discover_posts.py` script uses `GET /posts/{post_urn}/comments` to fetch commenters. The response has a specific structure that differs from the user profile endpoint. See `references/unipile-commenter-api.md` for the full field reference.

**Comment object fields:**
```python
{
  'id': '...',           # Unipile comment ID
  'author': 'Benjamin S.',  # <-- NAME IS HERE, at top level
  'author_details': {
    'id': 'ACoAA...',       # Unipile member ID
    'headline': 'VP Sales',  # Only headline — NO name fields
    'profile_url': 'https://www.linkedin.com/in/benjamins',
    'network_distance': 'DISTANCE_3',
  },
  'text': 'Great post!',
  'date': '2026-06-08T14:00:18.240Z',
}
```

**Critical: name is NOT in `author_details`.** The `author_details` dict has `headline`, `profile_url`, `network_distance`, and `id` — but NO `name`, `first_name`, `last_name`, or `full_name`. The display name is at the top level: `comment['author']`.

**Bug that hit in production:** `discover_posts.py` originally used an undefined `name` variable (a leftover from copy-paste), producing `NameError: name 'name' is not defined` at line 213. Fixed by extracting `commenter.get('author')`.

**Pitfall while debugging:** `author_details.profile_url` contains the full URL (e.g. `https://www.linkedin.com/in/benjamins`), NOT the public_id. Extract the public_id with:
```python
public_id = details.get('profile_url', '').split('/in/')[-1] if '/in/' in details.get('profile_url', '') else ''
```

**ICP scoring from comment text:** The commenter's `headline` (in `author_details`) is available for scoring roles/titles. The `text` field (top level) is the comment body — score for pain signals here.

## Personalization Hooks

Good hooks (use these):
- Specific post they wrote (quote it)
- Company milestone (funding, launch, hire)
- Industry-specific challenge they mentioned
- Content they shared with their own take

Bad hooks (never use):
- "Great content" / "Love your posts"
- Generic job title congratulations
- Anything already in their headline
- Fabricated mutual connections

## Connection Acceptance Detection

**Unipile API details:** See `references/unipile-dsn.md` for exact API key location, base URL, account IDs, and verified/blocked endpoints.

For blank connection requests (the correct approach), there is no chat created on acceptance -- so the `new_message` webhook never fires. The only webhook option for acceptances is `new_relation`, which Unipile warns has up to 8h delay because it polls LinkedIn at random intervals to avoid detection. Polling every 5 minutes via `/users/relations` is faster and more reliable.

**Recommended technique: stateful delta tracking**
1. First run: snapshot all current relation `public_id`s to persistent state file (e.g., `~/.hermes/data/known_relations.json`)
2. Every 5 minutes: fetch relations again, compute `current_set - known_set`
3. New public_ids = acceptances since last check
4. Cross-reference against `stage=0` + `status=active` + `account_id` bound leads
5. Advance matches to `stage=1 (Open)`, generate opener draft, queue for Telegram approval
6. Append new public_ids to `known_relations.json`

**Critical notes:**
- Do NOT use `created_at` from the relations endpoint -- it is missing or stale for most LinkedIn connections
- Do NOT try chat-detection for blank invites -- no chat thread exists until someone sends a message
- The `added_recent` sort on `/users/relations` returns OLDEST first, not newest. It is useless for finding recent acceptances.
- `/users/invitations/sent` returns 404; `/users/invitations` returns empty. These endpoints do not work.

**Why not webhooks for blank invites?**
- `new_relation`: 8h delay max, often slower than 5-minute polling
- `new_message`: never fires for blank invites (no chat created)
- Webhooks are useful for replies (`new_message` is real-time for inbound DMs), but not for acceptance detection with blank request strategy.
