#!/usr/bin/env python3
"""
Draft Quality Checker -- Scans pending drafts for truncation and structural issues.
Returns JSON with per-draft flags. Designed to be called from approval_gate.py
or standalone during cron runs.

Truncation heuristics:
  - Last word ends with a sharp cut-off (e.g., "sa?" when ? is not part of the word)
  - Text ends with a word fragment < 3 chars (stub like "th", "co")
  - Text ends mid-sentence (no period, question mark, or exclamation within last 20 chars)
  - Contains raw HTML entities (&amp;, &lt;, etc.)
  - Contains unicode mangling artifacts
"""

import json
import re
import sys
import os

# Known non-truncation patterns: valid closing words that are short
VALID_SHORT_ENDINGS = {'a', 'an', 'at', 'be', 'by', 'do', 'go', 'he', 'if', 'in',
                       'is', 'it', 'me', 'my', 'no', 'of', 'on', 'or', 'to', 'up',
                       'us', 'we', 'I', 'ok', 'okay', 'go', 'hi', 'dm',
                       'ceo', 'cfo', 'cto', 'b2b', 'b2c', 'saas', 'ai',
                       'hr', 'roi', 'kpi', 'crm', 'pr', 'cpa', 'mrr', 'arr',
                       'sdr', 'bd', 'ux', 'seo', 'ppc'}

# Incomplete dangling prefixes (ligature or word start that suggests truncation)
TRUNCATION_STUBS = {
    'th', 'co', 'de', 're', 'pr', 'ex', 'ad', 'ap', 'au', 'wa', 'wo', 'wh',
    'bu', 'di', 'su', 'pu', 'cr', 'gr', 'st', 'sp', 'tr', 'fr', 'dr', 'fl',
    'pl', 'cl', 'bl', 'gl', 'sl', 'sc', 'sk', 'sm', 'sn', 'sw', 'tw', 'dw',
    'qu', 'sq', 'str', 'spr', 'shr', 'sch',
}


def check_text(text):
    """
    Check a single draft text for quality issues.
    Returns dict: {issue_key: bool, detail: str}
    """
    if not text:
        return {'empty': True, 'truncated': False, 'html_entity': False,
                'unicode_mangle': False, 'no_ending': True, 'detail': 'empty text'}

    text = text.strip()
    issues = {'empty': False, 'truncated': False, 'html_entity': False,
              'unicode_mangle': False, 'no_ending': False, 'detail': []}

    # 1. Check for HTML entities
    html_patterns = [r'&amp;', r'&lt;', r'&gt;', r'&quot;', r'&#\d+;', r'&[a-z]+;']
    for pat in html_patterns:
        if re.search(pat, text, re.IGNORECASE):
            issues['html_entity'] = True
            issues['detail'].append(f"HTML entity found: {re.search(pat, text).group()}")

    # 2. Check for unicode mangling
    replacement_chars = set('\ufffd\ufffe\uffff\ue000')  # replacement chars, BOM
    if any(c in replacement_chars for c in text):
        issues['unicode_mangle'] = True
        issues['detail'].append("Unicode replacement chars found")

    # 3. Check text ending
    if not text.endswith('.') and not text.endswith('?') and not text.endswith('!'):
        # If the text is short (<30 chars) it might be fine, but flag long texts
        if len(text) > 30:
            issues['no_ending'] = True
            issues['detail'].append("No ending punctuation")

    # 4. Check for truncation via last word analysis
    last_word_match = re.search(r'(\w+)\W*$', text)
    if last_word_match:
        last_word = last_word_match.group(1).lower()
        # Remove trailing punctuation for analysis
        last_word_clean = re.sub(r'[^a-zA-Z0-9]', '', last_word)

        # Check: last word ends with standalone '?' or similar (e.g. "Opu?" means "Opus?" was cut)
        # This catches cases where the word is clearly cut off by a question mark
        if last_word_clean and text.strip()[-1] == '?':
            # Check if the word before ? is a known valid word
            if last_word_clean not in VALID_SHORT_ENDINGS and len(last_word_clean) > 1:
                # It might be a valid question word like "why?", "how?", "what?", "who?"
                if last_word_clean not in {'why', 'how', 'what', 'who', 'when', 'where',
                                            'which', 'whose', 'whom', 'does', 'can', 'will',
                                            'would', 'could', 'should', 'shall', 'are', 'is',
                                            'am', 'do', 'have', 'has', 'had', 'did', 'was',
                                            'were', 'been', 'being'}:
                    issues['truncated'] = True
                    issues['detail'].append(f"Last word '{last_word}' ends with ? — possible truncation")

        # Check: last word is a bare fragment stub
        elif last_word_clean in TRUNCATION_STUBS and len(last_word_clean) <= 4:
            issues['truncated'] = True
            issues['detail'].append(f"Last word '{last_word_clean}' is a truncation stub")

        # Check: ending with a possessive or punctuation where word seems incomplete
        elif re.search(r'[a-z][a-z][?]\s*$', text):  # like "Opu?" (3-letter + ?)
            word_before_q = last_word_clean.rstrip('?')
            if word_before_q and word_before_q not in VALID_SHORT_ENDINGS and \
               word_before_q not in {'why', 'how', 'what', 'who', 'when', 'where'}:
                issues['truncated'] = True
                issues['detail'].append(f"Text ends with '{word_before_q}?' — possible truncation")

    # 5. Check for buffer overflow artifacts
    if re.search(r'(?:\.{4,})|(?:\\x[0-9a-f]{2})|(?:&#\d+;)', text):
        buffer_flag = False
        for pat_detail in [('......', 'ellipsis overflow'), ('\\x', 'hex escape'), ('&#', 'HTML entity')]:
            if pat_detail[0] in text:
                issues['detail'].append(f"Buffer artifact: {pat_detail[1]}")
                buffer_flag = True
        if buffer_flag:
            issues.setdefault('truncated', False)

    issues['detail'] = '; '.join(issues['detail'])
    return issues


def check_drafts(drafts):
    """
    Accepts list of draft dicts (with 'id', 'draft_text', 'full_name', 'stage' keys).
    Returns list of flagged draft dicts, each with added 'quality' key.
    """
    results = []
    for draft in drafts:
        quality = check_text(draft.get('draft_text', ''))
        entry = dict(draft)
        entry['quality'] = quality
        if any([quality.get('truncated'), quality.get('html_entity'),
                quality.get('unicode_mangle'), quality.get('empty')]):
            results.append(entry)
    return results


def main():
    """Standalone: load drafts from DB and print quality report."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from db_schema import get_conn

    conn = get_conn()
    c = conn.cursor()
    c.execute('''
    SELECT m.id, m.draft_text, m.status, l.full_name, l.company, c.stage
    FROM messages m
    JOIN conversations c ON m.conversation_id = c.id
    JOIN leads l ON c.lead_id = l.id
    WHERE m.status IN ('draft', 'notified') AND m.direction = 'outbound'
    ORDER BY m.created_at ASC
    ''')
    drafts = [dict(r) for r in c.fetchall()]
    conn.close()

    if not drafts:
        print(json.dumps({"drafts_checked": 0, "flagged": [], "summary": "No pending drafts"}))
        return

    flagged = check_drafts(drafts)
    summary = {
        "drafts_checked": len(drafts),
        "flagged_count": len(flagged),
        "flagged": [
            {
                "id": d["id"],
                "full_name": d["full_name"],
                "stage": d["stage"],
                "truncated": d["quality"].get("truncated"),
                "html_entity": d["quality"].get("html_entity"),
                "unicode_mangle": d["quality"].get("unicode_mangle"),
                "no_ending": d["quality"].get("no_ending"),
                "empty": d["quality"].get("empty"),
                "detail": d["quality"].get("detail"),
                "text_snippet": d["draft_text"][:100],
            }
            for d in flagged
        ],
        "summary": f"{len(flagged)}/{len(drafts)} drafts flagged"
    }
    print(json.dumps(summary, indent=2))

    if flagged:
        sys.exit(10)  # non-zero exit signals quality issues found


if __name__ == '__main__':
    main()