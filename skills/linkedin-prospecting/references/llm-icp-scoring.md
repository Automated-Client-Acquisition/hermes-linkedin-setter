# LLM ICP Scoring

## Overview

Keyword-based ICP scoring (decision_kw / outbound_kw regex matching) is the **fallback** only. The **primary** scorer uses deepseek-chat via the Deepseek API to analyze every lead's headline against ICP criteria. LLM catches nuance keyword matching misses.

## New ICP Criteria (broadened per Cedric)

| Criterion | Max | What it catches |
|-----------|-----|-----------------|
| Decision maker | 3 | Founder, CEO, Director, VP, Head of, Owner, Principal, Partner, Chief |
| Relevant interest | 3 | **EITHER** outbound/GTM OR AI/automation — not just outbound |
| Service business | 2 | Agency, consultancy, professional services, B2B services, SaaS |
| Pain/explicit need | 2 | Struggling, frustrated, fixing, automating, optimizing, scaling, cost, deliverability |
| Location | -2 to 0 | Penalty for developing countries (except India) |

### Location Rule in Prompt (Added June 11)

The ICP_PROMPT in `llm_icp_scorer.py` now includes a LOCATION RULE section:

```
LOCATION RULE (MANDATORY):
- If location is a developing country (most of Africa, Latin America, South Asia excluding India, Southeast Asia), set score = 0 immediately.
- EXCEPTION: India is always allowed.
- EXCEPTION: Major tech hubs (Singapore, Dubai, Bangalore) are allowed.
- If location is empty/null, score normally based on headline alone.
- If location is a major economy (US, UK, Canada, Australia, NZ, most of Western Europe), score normally.
```

The `llm_score_batch()` function now includes `location` in each lead's data sent to the LLM. The `get_unscored_leads()` query also fetches `location` so it's available for scoring.

### Location Capture at Connection Time

Since the comment API doesn't return location, `send_connections.py` captures it from the profile fetch and stores it in `leads.location`. Then runs a blocklist check against it.

Score guide:
- **9-10**: Decision maker with both outbound AND AI/automation. Perfect.
- **7-8**: Decision maker with EITHER outbound OR AI/automation. Strong.
- **5-6**: Decision maker (weak other signal) or non-DM with strong relevant interest. Moderate.
- **3-4**: Weak role + weak signal.
- **0-2**: No match. Skip.

## Scripts

### `scripts/llm_icp_scorer.py` (PRIMARY)

Batch-scorer that calls deepseek-chat via Deepseek API. Key design:

- **API key**: DEEPSEEK_API_KEY from .env. Falls back to OPENAI_API_KEY (gpt-4o-mini) if Deepseek key absent.
- **Batch size**: 25 leads per API call (max_tokens=4096, temperature=0.1)
- **Auth**: Reads `DEEPSEEK_API_KEY` from environment or profile .env. Static key — no OAuth expiry issues.
- **API endpoint**: `https://api.deepseek.com` with model `deepseek-chat`. Uses Deepseek's own API (cheapest at ~$0.14/M input tokens), NOT OpenRouter or Nous OAuth (both had auth stability issues).
- **Cost**: ~$0.03 per 295 leads
- **Speed**: ~15-30s per batch of 25

### `scripts/icp_analyzer.py` (FALLBACK — keyword regex)

Used for fast/simple scoring when LLM not available. Contains the same AI/automation keywords as the LLM criteria. Runs 5 min before each connection sender cron as a safety net.

## Pipeline Order (Updated June 9, 2026)

```
Post discovery (06:00, 16:00)
    → Batch LLM-score at import time (inline, ~30s per 50 leads)
    → Only save A-class (score 9+) to DB
    → Connection sender picks best at next 4-hourly run
```

The old cron-based LLM scorer (`linkedin-llm-icp-scorer` at 08:30, 20:30) is retained as a safety net for manually imported leads or leads entering through other paths.

## Discovery-Time Scoring

`discover_posts.py` now scores new leads inline via `batch_llm_score_and_filter()`:

1. Scrapes ALL commenters (cursor pagination, no cap)
2. Batches them into groups of 50
3. Sends each batch to Deepseek for scoring
4. Only returns candidates scored 9+
5. Falls back to keyword scoring (`fallback_score_and_filter()`) if Deepseek API is unavailable

This replaced the old approach of keyword-scoring at discovery time, then re-scoring with LLM 30 min later via cron.

## Cron Jobs

- `linkedin-post-discovery`: `0 6,16 * * *` — no_agent=true, runs `run_post_discovery.py`. **Primary scoring path** — batch LLM-scores at import time.
- `linkedin-llm-icp-scorer`: `30 8,20 * * *` — no_agent=true, runs `run_llm_icp_scorer.py`. Safety net for leads entering through non-discovery paths.
- `linkedin-icp-analyzer`: `55 23,3,7,11,15,19 * * *` — no_agent=true, runs `run_icp_analyzer.py`. Keyword fallback — now largely vestigial since discovery scores at import time.

## A-Class Filter for Approval

Only `icp_score >= 9` leads generate drafts that reach Cedric's Telegram. Implemented in:

1. `db_schema.get_pending_drafts()` — SQL query now has `AND l.icp_score >= 9`
2. `run_acceptance_detector.py` — checks score after generating draft, auto-rejects if < 9

Score 5-8 leads still receive connection requests and their drafts are generated (for thread history), but they are immediately set to `status='rejected'` — no Telegram notification, no Cedric attention.

## History

Previously the system used pure keyword matching (regex on headline). Cedric directed:
1. "You need llm analyse them" — upgrade from keyword to LLM scoring
2. "we don't only want outbound people, anyone who is looking to automate or interested in ai, and decision maker is a good fit" — broaden criteria beyond just outbound/GTM

Built June 9, 2026. Backfilled 295 leads in initial run.
