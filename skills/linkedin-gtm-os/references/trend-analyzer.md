# Trend Analyzer — Reference

## Script Location

`/root/.hermes/plugins/linkedin-dm-setter/data/scripts/trend_analyzer.py`
(283 lines)

Not in the profile scripts dir — it's a plugin-level script shared across
profiles. The profile has its own `trending_discovery.py` (lead sourcing) which
is a different tool. Trend analyzer is content intelligence; trending discovery
is lead sourcing.

## The `expanduser('~')` Path Trap

The script opens `influencers.json` via:
```python
inf_file = Path(os.path.expanduser(
    '~/.hermes/profiles/linkedin-setter/data/influencers.json'))
```

In a profile session where `HOME=/root/.hermes/profiles/linkedin-setter/home`,
this resolves to:
```
/root/.hermes/profiles/linkedin-setter/home/.hermes/profiles/linkedin-setter/data/influencers.json
```
...which does NOT exist. Same issue for the Obsidian vault save path.

**Fix:** Set `HOME=/root` in the process environment before running.

### The Wrapper Pattern (Proven)

```bash
#!/bin/bash
export HOME=/root
cd /root/.hermes/profiles/linkedin-setter
source .env 2>/dev/null
exec python3 /root/.hermes/plugins/linkedin-dm-setter/data/scripts/trend_analyzer.py
```

Save to `/tmp/run_trend_analyzer.sh`, then `bash /tmp/run_trend_analyzer.sh`.

## Data Flow

1. Loads `influencers.json` from the profile data dir (26 influencers as of June 2026)
2. Skips influencers with `provider_id: null` (~12 of 26 have null provider_id)
3. For each valid influencer, calls `GET /users/{provider_id}/posts` with `limit=10`
4. Filters posts by engagement threshold: `comments >= 20 AND reactions >= 50`
5. For the top 10 viral posts, fetches comments via `GET /posts/{urn}/comments`
6. Scans comments for pain-point keywords (from `THEME_CATEGORIES['pain_points']`)
7. Saves report to two locations:
   - Obsidian vault: `~/obsidian-vault/.../linkedin-trend-report.md`
   - Local data: `~/.hermes/profiles/linkedin-setter/data/trend-report.md`

## Theme Categories (from the script)

| Category | Keywords |
|----------|----------|
| pain_points | struggling, frustrated, expensive, cost, complexity, deliverability, tool sprawl, too many tools, hiring sdr, scaling, broke, failing, not working, waste, burnout, overwhelmed, stuck, plateau, churn, attrition |
| solutions | ai, automation, agent, claude, gpt, system, stack, workflow, pipeline, framework, playbook, template, consolidate, replace, automate, scale, optimize |
| tools_mentioned | apollo, clay, smartlead, instantly, heyreach, salesloft, outreach, hubspot, salesforce, pipedrive, lemlist, mailshake, reply.io, phantombuster, clearbit, zoominfo |
| topics | cold email, outbound, sdr, sales development, lead generation, pipeline, booked calls, agency, consultancy, b2b, saas, prospecting, cold outreach, gtm, go-to-market, revenue, growth, scaling, fractional, revops |
| emotions | love, hate, excited, frustrated, amazed, shocked, worried, confident, skeptical, hopeful, desperate |

## Typical Output Range

Based on 26 influencers (14-15 with valid provider_ids):
- **Viral posts found:** 80-120 range (86 in June 2028 run)
- **Pain-point comments:** 1-5 range (limited by comment fetching depth)
- **Report length:** ~150-200 lines markdown

## After Running: Tracking Doc Updates

The trend analyzer is a content run, not a pipeline ops run. Update:

1. **"Influencers tracked"** count in the Current Numbers table
2. **Last Run section** — add the trend analysis as the primary activity
3. **Previous Runs** — move the old Last Run down

The usual pipeline reconciliation (stage counts, sent messages, drafts) is
secondary during a trend analysis run — the content intelligence is the
headline output.

## Telegram Report Format (Proven)

```python
import sys
sys.path.insert(0, '/root/.hermes/profiles/linkedin-setter/scripts')
from approval_gate import send_telegram

message = """📊 *LinkedIn Trend Report* — Weekly

*Top 5 Trending Themes:*
1. 🔥 AI/Claude dominates — 61 mentions of AI, 20 of Claude
2. 💰 Cost & pricing pain — 6 mentions, people hitting limits
...

*Stats:* 26 influencers | 86 viral posts analyzed"""

send_telegram(message)
```

The `send_telegram` function handles chat ID, parse mode, and auth internally.
It reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_HOME_CHAT_ID` from the env.

## Pitfalls

- **`provider_id: null` influencers are silently skipped.** If you add new
  influencers without provider IDs, they won't contribute to the analysis.
  Run `trending_discovery.py` first to populate provider_ids.
- **Comment extraction is shallow.** The script only fetches the first 20
  comments on the top 10 posts. Pain-point comments found will be <10 most runs.
- **The script doesn't deduplicate posts across accounts.** Both Unipile
  accounts see the same public posts, so running from a single account is fine.
- **Script uses `db_schema` import but never calls it.** The `from db_schema
  import get_conn` import is vestigial — the script only needs Unipile API.
- **No multi-account support.** The script only uses `api.account_id` from env
  (Cedric FR). See `linkedin-prospecting` skill's multi-account pattern if
  dual-account post fetching is needed.
