# Truncated Hook Patterns — Diagnostic Reference

Observed truncation signatures from LinkedIn post comment scraping.
When a personalization hook is too long or the scraper hits LinkedIn's
preview truncation boundary, the hook carries the cutoff through to the
final draft text.

## Pattern 1: Mid-Word Cutoff with `?`

**Draft text ends with a word fragment followed by `?`.**

The question mark is the draft generator's appended question — it got
tacked onto a chopped word, making the fragment look like a sentence end
when it's actually a broken hook.

| Raw ending | Likely intended | Root cause |
|-----------|----------------|------------|
| `...Claude Opu?` | `...Claude Opus — curious how that's going?` | Scraper hit word boundary before "Opus" |
| `...the sa?` | `...all of the sales stuff?` or `...the same?` | Scraper cut at "sa" of "sales" or "same" |
| `...his th?` | `...his thoughts on that?` | Cut at "th" of "thoughts" |
| `...about co?` | `...about cold email?` or `...about content?` | Cut at "co" prefix |
| `...with Cla` | `...with Claude?` | Cut at "Cla" of "Claude" — stops at first 3 chars of name |

**Detected by:** `check_draft_quality.py` rule #4 — checks if last word
before `?` is a known valid word. Fragments like `Opu`, `sa`, `th`, `co`
are not in `VALID_SHORT_ENDINGS` and are not valid question words.

## Pattern 2: Bare Fragment Stub

**Draft text ends with a short fragment that is a known prefix/stub.**

`TRUNCATION_STUBS` in the checker: `{th, co, de, re, pr, ex, ad, ap,
au, wa, wo, wh, bu, di, su, pu, cr, gr, st, sp, tr, fr, dr, fl, pl,
cl, bl, gl, sl, sc, sk, sm, sn, sw, tw, dw, qu, sq, str, spr, shr,
sch}`

A draft ending in any of these with no closing punctuation is 90%+
certain to be truncated.

**Newly observed (2026-06-07):**
- `...with Cla` — "Cla" is the stub for "Claude". Unlike Pattern 1's `Opu?`, this one was caught mid-word without a trailing `?` because the hook ended before the generator could append a question mark.
- `...all of t` — "t" is the stub for "the". This pattern is easy to miss because "of t" looks like a typo rather than truncation. Add "t" to watchlist.

## Pattern 3: No Ending Punctuation (long text)

If the draft is >30 chars and doesn't end with `.`, `?`, or `!`, it
may be a mid-sentence cutoff. The generator always ends with a period or
question mark, so no ending = broken.

**Corner case:** Stage 1 openers often end with `?` (they are questions).
If a draft ends without any punctuation, something went wrong.

## Pattern 4: HTML Entities or Unicode Artifacts

Raw HTML entities (`&amp;`, `&lt;`, `&#123;`) or unicode replacement
chars (`\ufffd`) in the hook text mean the scraper ingested encoded or
garbled content. These are never intentional.

## Root Cause

The draft generator template is:

```
"hey {{first_name}}, saw you on {{author}}'s post about {{personalization_hook}}? {{first_question}}?"
```

The `personalization_hook` is scraped from the post's preview text or
the comment preview. LinkedIn's UI truncates long comments at ~200-300
chars with an ellipsis. The scraper grabs the truncated preview, not
the full text.

**Fix at source:**
1. If the post has a "see more" link, fetch the full post body
2. Use the comment API (expand full comment) instead of preview text
3. Keep hooks under 80 chars to avoid triggering truncation at any level

## How to Fix a Truncated Draft (Mid-Run)

If a truncated draft is already in `notified` status and waiting for
Cedric's approval, the fastest fix is:

1. Note the truncated ending from the draft text
2. When Cedric replies `approve N <edited text>`, provide the corrected
   version with a complete hook

Example:
```
Cedric: approve 48 hey John, saw you built a Fractional SDR with Claude
        — curious what motivated you to go that route?
```

For a structural fix, re-scrape the lead's latest activity and regenerate
the draft with a shorter, complete hook.
