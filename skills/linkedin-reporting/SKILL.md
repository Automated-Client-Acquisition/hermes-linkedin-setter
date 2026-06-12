---
name: linkedin-reporting
description: "Funnel metrics, weekly report, and A/B testing for LinkedIn DM Setter."
version: 1.0.0
platform: linux
metadata:
  hermes:
    tags: [linkedin, reporting, metrics, ab-testing]
---

# LinkedIn Reporting

## Weekly Report (Every Friday 17:00 UTC)

Report to Cedric via Telegram:

### Funnel Snapshot
```
CONNECTS SENT: <n>
ACCEPTED: <n> (<rate>%)
REPLIED: <n> (<rate>%)
BOOKED: <n> (<rate>%)
SHOWED: <n> (<rate>%)
```

### Benchmark Comparison
| Metric | Target | Actual | Status |
|--------|--------|--------|--------|
| Accept rate | 35-40% | X% | OK/FLAG |
| Reply rate | 50% | X% | OK/FLAG |
| Show-up rate | 80% | X% | OK/FLAG |

Flag any stage below target as the bottleneck.

### A/B Test Results
| Variant | Sends | Replies | Reply Rate | Status |
|---------|-------|---------|------------|--------|
| A: [text] | N | N | X% | KEEP/KILL |
| B: [text] | N | N | X% | KEEP/KILL |

Kill threshold: <30% reply rate after 20+ sends.

### Three Suggestions for Next Week
1. [Specific opener/ICP/filter change]
2. [Timing or follow-up adjustment]
3. [New experiment to try]

## Data Collection

Query the SQLite DB for:
- Total leads by stage
- Messages sent/replied/booked/showed
- Opener variant performance
- Time-to-reply averages
- Disqualification reasons (top patterns)

## Funnel Math

If Cedric wants X calls/week:
- Need X/0.8 shows (80% show rate)
- Need X/0.8/0.2 bookings (20% book rate)
- Need X/0.8/0.2/0.5 replies (50% reply rate)
- Need X/0.8/0.2/0.5/0.375 accepts (37.5% accept rate)
- Need X/0.8/0.2/0.5/0.375 connects (100% send rate)

Example: 5 calls/week needs ~420 connection requests/week.
Since cap is 200/week, need ~2 weeks of sending per 5-call target.

## Experiment Tracking

Log each experiment:
- hypothesis (what we're testing)
- variant_a (control)
- variant_b (challenger)
- start_date, end_date
- sends_a, replies_a, rate_a
- sends_b, replies_b, rate_b
- winner (A/B/tie)
- action_taken (keep/kill/iterate)
