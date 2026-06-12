# LinkedIn DM Setter — Hermes Profile

A full-stack autonomous LinkedIn DM outreach pipeline for Hermes Agent.
Installs as an isolated profile with its own scripts, skills, cron jobs,
and conversation database.

## What You Get

- **6 LinkedIn skills** — prospecting, outreach, CRM, reporting, GTM-OS
- **23 Python scripts** — connection sending, reply monitoring, draft generation, approval gate, ICP scoring, post discovery, health checks
- **8 cron jobs** — runs every 5-10 minutes for real-time pipeline operations
- **SQLite conversation database** — tracks every lead through a 9-stage state machine
- **Telegram approval gate** — drafts sent to your Telegram for approval before sending
- **Unipile integration** — send connection requests and DMs via Unipile API

## Prerequisites

- Hermes Agent v0.12.0+
- A [Unipile](https://www.unipile.com/) account with a connected LinkedIn profile
- A [Telegram bot](https://t.me/BotFather) token
- An [OpenAI API key](https://platform.openai.com/api-keys)

## Install

```bash
hermes profile install https://github.com/Automated-Client-Acquisition/hermes-linkedin-setter
```

The installer will prompt you for:

| Variable | Description |
|----------|-------------|
| `UNIPILE_API_KEY` | Your Unipile API key |
| `UNIPILE_BASE_URL` | Unipile API endpoint (default: api13.unipile.com:14389) |
| `UNIPILE_LINKEDIN_ACCOUNT_ID` | Your connected LinkedIn account ID in Unipile |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_HOME_CHAT_ID` | Your Telegram chat ID |
| `OPENAI_API_KEY` | For draft generation |
| `DEEPSEEK_API_KEY` | (optional) For LLM ICP scoring |

After install, activate the profile:

```bash
hermes profile use linkedin-setter
hermes
```

## Customize

1. **Edit `SOUL.md`** — replace the ICP, offer, and voice with yours
2. **Edit `scripts/icp_analyzer.py`** — tune the scoring criteria to your ICP
3. **Enable/disable cron jobs** — `hermes cron list` then `hermes cron enable <id>`

## Architecture

```
LinkedIn DM Setter Pipeline:

  [Lead Sourcing] → [ICP Scoring] → [Connection Send] → [Accept Detect]
      ↓                                                      ↓
  [Post Discovery]                                     [Opener Draft]
      ↓                                                      ↓
  [Reply Monitor] ← [Stage 1-9 State Machine] ← [Approval Gate (Telegram)]
```

Cron jobs run as `no_agent=true` script-executors — zero LLM overhead per tick.
Only the weekly report uses agent-based reasoning.

## Filesystem

```
~/.hermes/profiles/linkedin-setter/
├── SOUL.md              ← Your agent persona (edit this!)
├── config.yaml          ← Hermes config (preserved on update)
├── distribution.yaml    ← Distribution manifest
├── scripts/             ← 23 Python operation scripts
├── skills/              ← 6 LinkedIn skills
│   ├── linkedin-setter/
│   ├── linkedin-crm/
│   ├── linkedin-gtm-os/
│   ├── linkedin-outreach/
│   ├── linkedin-prospecting/
│   └── linkedin-reporting/
├── cron/jobs.json       ← 8 cron job definitions
└── data/                ← Created at runtime
    └── conversations.db ← SQLite conversation database
```

## Update

```bash
hermes profile update linkedin-setter
```

Distribution-owned files (skills/, scripts/, cron/) are replaced on update.
Your `config.yaml` is preserved. Your `.env`, `auth.json`, `memories/`,
`sessions/`, and `data/conversations.db` are never touched.
