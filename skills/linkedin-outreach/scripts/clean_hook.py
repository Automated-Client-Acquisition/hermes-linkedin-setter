#!/usr/bin/env python3
"""
Standalone hook sanitization module for LinkedIn DM Setter.

Detects and removes truncation artifacts from scraped LinkedIn
post text. LinkedIn's API returns truncated text when posts exceed
a character limit, often cutting off mid-word.

Import from any cron script or module:
    from scripts.clean_hook import clean_hook
    safe_hook = clean_hook(raw_hook)

Or run standalone:
    echo "saw you on John's post about gratitude shout to the sa" | python3 clean_hook.py
"""

import re


def clean_hook(raw_hook):
    """
    Sanitize a personalization hook: strip truncation artifacts.

    LinkedIn's API often returns truncated post text with mid-word cutoffs.
    Detects: trailing ellipsis, bare word fragments (< 4 chars without
    end punctuation), and newlines embedded in scraped text.

    Falls back to 'your recent work' when the cleaned text is too short.
    """
    if not raw_hook:
        return 'your recent work'

    text = raw_hook.replace('\n', ' ').strip()

    # Under 30 chars or has end punctuation — likely not truncated
    # (except ellipsis which is a truncation marker, not a sentence end)
    has_ellipsis = re.search(r'[.\N{HORIZONTAL ELLIPSIS}]{3,}\s*$', text)
    if len(text) < 30 or (text[-1] in '.!?' and not has_ellipsis):
        return text

    words = text.split()
    if not words:
        return 'your recent work'

    # 1. Remove trailing ellipsis + preceding word
    if has_ellipsis:
        text = re.sub(r'\s*[.\N{HORIZONTAL ELLIPSIS}]{3,}\s*$', '', text)
        words = text.split()
        if len(words) > 1:
            text = ' '.join(words[:-1])
        elif len(words) == 1 and len(words[0]) < 15:
            return 'your recent work'
        if text and text[-1] in '.!?':
            return text
        words = text.split()

    # 2. Remove trailing word fragments: < 4 chars without end punctuation
    while words and len(words) > 1:
        last = words[-1]
        clean = last.rstrip('.,!?;:\'"')
        if len(clean) <= 3 and last[-1] not in '.!?':
            words = words[:-1]
        else:
            break

    if not words:
        return 'your recent work'

    text = ' '.join(words)

    # 3. Fallback if too short or meaningless
    if len(text) < 15:
        return 'your recent work'
    words = text.split()
    if len(words) <= 3:
        return 'your recent work'

    return text


def main():
    import sys
    if not sys.stdin.isatty():
        for line in sys.stdin:
            line = line.strip()
            if line:
                print(clean_hook(line))
    elif len(sys.argv) > 1:
        print(clean_hook(' '.join(sys.argv[1:])))
    else:
        # Self-test
        tests = [
            ("truncated 'sa'", "saw you on John's post about gratitude shout to the sa",
             "saw you on John's post about gratitude shout"),
            ("truncated 'the'", "saw you on Jane's post about the new approach to the",
             "saw you on Jane's post about the new approach"),
            ("ellipsis", "saw you on Bob's post about the future of outbound...",
             "saw you on Bob's post about the future"),
            ("clean long", "saw you on Vanesa's post about building a Fractional SDR with Claude",
             "saw you on Vanesa's post about building a Fractional SDR with Claude"),
            ("clean short", "saw your post about sales", "saw your post about sales"),
            ("empty", "", "your recent work"),
        ]
        for name, inp, expected in tests:
            result = clean_hook(inp)
            status = "✓" if result == expected else "✗"
            print(f"  {status} {name:20s} | {result}")


if __name__ == '__main__':
    main()
