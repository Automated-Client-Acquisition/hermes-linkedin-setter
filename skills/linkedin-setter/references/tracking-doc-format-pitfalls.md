# Tracking Doc Format Pitfalls

The Obsidian tracking doc at `/root/obsidian-vault/clients/automatedclientacquisition/growth/social/linkedin-dm-setter-tracking.md` has a **mixed format history** — some sections are clean markdown, some are nested inside table cells (pipe-surrounded). This creates cleanup hazards when using `patch()`.

## The Pipe-Surround Format

Legacy formatting wraps certain sections (`## Last Run`, `## Previous Runs`) in Obsidian table-cell syntax. The actual file content looks like:

```
||||||||## Last Run (2026-06-08 02:16 UTC)
|||||||||||||
||||||||||||||- Telegram approval poller: 0 commands processed
```

Not like the clean rendered version:

```
## Last Run (2026-06-08 02:16 UTC)

- Telegram approval poller: 0 commands processed
```

Both formats can coexist in the file when incomplete cleanup leaves a duplicate.

## Patch Failure Pattern

**When the `old_string` doesn't include the pipe characters, `patch()` won't match the
pipe-surrounded version.** The agent only sees the clean markdown representation (from
`read_file`), but the actual file contains pipes. Result: the clean markdown patch
applies, creating a **duplicate section** alongside the still-present pipe-wrapped original.

**Expected behavior:** Replace existing section with new content.
**Actual behavior:** New clean section added, old pipe-wrapped section remains untouched.
Future cron runs accumulate duplicate entries.

## Cleanup Protocol

When updating Last Run / Previous Runs in a tracking doc with mixed format:

### Step 1 — Read FULL file before any patch

Always read the full file to detect pipe-surrounded content that won't appear
in partial reads:

```python
read_file(path=tracking_doc_path)  # read the whole thing
scan for pipe characters: '|||||||'
```

If pipe-surrounded sections exist, the read_file output will show them with the
pipe characters visible (they're plain text, not markdown-rendered).

### Step 2 — Use max-context patches

When replacing a pipe-surrounded section, include enough surrounding pipes in
`old_string` to uniquely match. The pipes are literal characters:

```
old_string="||||||||## Last Run (2026-06-08 02:16 UTC)"
new_string="## Last Run (2026-06-08 02:23 UTC)"
```

### Step 3 — Re-read after each patch to check for duplicates

After applying a patch, re-read the region near the edit point. If two Last Run
sections exist (one clean, one pipe-wrapped), the pipe one was missed.

### Step 4 — Remove pipe-wrapped duplicates

The correct old_string for a pipe-surrounded multi-line block includes the pipes
on every line. Example:

```
old_string="""||||||||## Last Run (2026-06-08 02:16 UTC)\n

  ||||||||||||||\n

  |||||||||||||||- Telegram approval poller: 0 commands processed\n
  ..."""
new_string=""  # empty string = delete
```

### Step 5 — Catch-zero pipeline inspection

After cleanup, scan for remaining pipe artifacts:

```bash
grep -n '^|' /path/to/tracking.md | head -30
```

Look for lines that start with `|` but are NOT inside a markdown table (have `|` 
without a matching table row pattern). These are orphaned pipe-surrounded content.

## The `read_file` Display Ambiguity (New Pitfall)

**Problem:** When `read_file` outputs `LINE_NUM|CONTENT`, the pipe separator `|` between the line number and content is the **same character** used as the tracking doc's table-cell pipe prefix. This makes it easy to misread the actual pipe count in the file.

### How it manifests

The read_file output format is: `LINE_NUM|CONTENT`

So a file line with content `|## Last Run` displays as:

```
103||## Last Run
```

Breaking this down: `103` = line number, `|` = read_file separator, `|## Last Run` = actual file content. The visual `||` is **two different things** — one is the tool's separator, one is file content.

### What goes wrong

You think the file has `||` (double-pipe) prefix when it actually has `|` (single-pipe). Your `old_string` in `patch()` uses `||` on the remaining lines when the real file has only `|`. The fuzzy match may still find the target, but the replacement introduces extra pipes, corrupting the format.

### How it bit this session (2026-06-08 03:18 UTC)

1. Read `read_file` output showing `103||## Last Run` (seemed like double-pipe content)
2. Wrote `old_string` with `||` for remaining lines: `||- Telegram approval poller...`
3. `patch()` fuzzy-matched successfully (close enough) but wrote `||-` replacing the real `|-`
4. Result: the middle lines had triple-pipe artifacts (`|||`)
5. Had to read, detect, and re-patch with correct single-pipe `old_string`

### Detection

After any tracking doc patch, run:

```bash
grep -nE '^\|\|' /root/obsidian-vault/clients/automatedclientacquisition/growth/social/linkedin-dm-setter-tracking.md
```

Lines starting with `||` that are NOT part of a table row (the table rows use `|column|column|`) are artifacts — real table-cell lines should start with exactly one `|`.

### Rule of thumb

When reading the tracking doc's Last Run/Previous Runs sections via `read_file`:

| read_file visual (after line number) | Actual file prefix | Example line type |
|---|---|---|
| Visual `|#` — 1 pipe + `#` | 0 pipes — no prefix | `#` heading (clean markdown — no table-cell wrapping) |
| Visual `||#` — 2 pipes + `#` | 1 pipe — `|#` heading | `#` heading inside table cell |
| Visual `|||#` — 3 pipes + `#` | 2 pipes — `||#` heading | Nested `##` heading inside table cell |
| Visual `||-` — 2 pipes + `-` | 1 pipe — `|-` bullet item | Bullet item inside table cell |
| Visual `|||-` — 3 pipes + `-` | 2 pipes — `||-` bullet item | Nested bullet inside double-wrapped cell |
| Visual `||` — 2 pipes alone | 1 pipe — `|` empty line | Blank line separator in table cell |
| Visual `|| | Value |` — 2 pipes + space + `|` + value | 1 pipe at content start — markdown table row `| Value | Count |` | Standard markdown table row inside table cell (the `|` IS content, not a prefix) |
| Visual `||` followed by `#`, `-`, or blank | See below | First content char determines type |

The visual pipe count after the line number is always: `read_file_separator(1) + actual_file_prefix(N)`. Memorize the pattern by line type (heading vs bullet vs blank), not by counting pipes every time.

**Pitfall: heading lines use TWO pipes (`||##`), not one.** The existing "subtract 1" rule works for bullet items (`||-` → `|-`) but misleads on headings — visual `|||##` should become `||##` (two pipes), not `|##` (one pipe). When in doubt, verify with `cat -A` via terminal before writing patch strings.

## The `read_file` Line Number Injection Trap (New: 2026-06-08 05:13 UTC)

**Pattern:** You construct `old_string` directly from `read_file` output, copying the `LINE_NUM|` prefix that the tool prepends to every line. The `patch()` target gets the line number text written into actual file content.

**How it manifests — concrete walkthrough:**

1. You read the tracking doc section you want to replace:
   ```
   read_file(path=tracking_doc, offset=103, limit=16)
   ```
   Output:
   ```
   103|||## Last Run (2026-06-08 05:11 UTC)
   104|
   105|- Approval gate: 0 commands processed
   ...
   ```

2. You construct `old_string` directly from this display — including the `103|`, `104|`, `105|` prefixes as literal text:
   ```python
   old_string="""103|||## Last Run (2026-06-08 05:11 UTC)
   104|
   105|- Approval gate: 0 commands processed
   ..."""
   ```

3. `patch()` fuzzy-matches the actual file content (which lacks the line numbers) and writes the replacement — but the replacement NOW CONTAINS the line numbers as real content. The file becomes:
   ```
   103|||## Last Run (2026-06-08 05:13 UTC)   ← "103" is now actual file text
   104|                                        ← "104" is now actual file text
   105|- Approval gate: 0 commands processed    ← "105" is now part of the bullet line
   ```

4. **Detection:** The diff looks correct (timestamp changed from 05:11 to 05:13) and `patch()` reports success. You don't notice the injection until you re-read the file or someone opens it.

5. In this session, the fix required a SECOND `patch()` call with the correct (line-number-free) old_string and new_string to strip all injected line numbers in one pass.

### Detection

After any tracking-doc patch that uses read_file output as old_string source, verify with `sed` (not `read_file` — read_file re-adds line numbers, masking the issue):

```bash
sed -n '103,116p' /path/to/tracking-doc.md
# Look for: lines starting with a digit followed immediately by a pipe
# "103|||## Last Run" → INJECTED (digit at position 0)
# "|||## Last Run" → CLEAN (no digit at position 0)
```

Do NOT use `read_file` for verification here — its display re-adds line numbers, so injected content vs. tool prefix is visually identical.

### Prevention — strip line numbers before constructing old_string

**Rule: never copy the full line from read_file output into old_string.**

When constructing old_string from read_file display, **manually strip** the `LINE_NUM|` prefix from every line. The content after the first `|` separator is the real file text.

With a multi-line block (10+ lines), it's safer to reconstruct old_string from the *new* content's logical shape — use `sed` to see the real file content, then copy from that instead:

```bash
sed -n '103,116p' /path/to/tracking-doc.md
```

This outputs raw file bytes. Use this as the source of truth for old_string construction, never `read_file`.

**Safer alternative: match only the parts that changed**

For Last Run/Previous Runs updates during sustained freeze, only the timestamp and the freeze count actually change. Use targeted sub-string patches instead of replacing the entire block:

```python
# Instead of replacing the whole Last Run block:
old_string="05:11 UTC"
new_string="05:13 UTC"

old_string="10 consecutive runs"
new_string="11 consecutive runs"
```

This completely avoids the line-number-injection vector because your old_string never touches the pipe-prefixed lines.

## Prevention (general tracking-doc hygiene)

**Always add a post-cleanup re-read check** after any tracking doc update:

```python
result = read_file(path=tracking_doc_path, offset=100, limit=30)
if '||||||' in str(result):
    print("WARNING: pipe-surrounded duplicates remain in tracking doc")
```

This catches the case where patch() matched the clean version but missed the
pipe-wrapped sibling.

## The Timestamp-Only Patch Trap (New: 2026-06-08)

**Pattern:** You just want to update a timestamp (e.g. `03:48 UTC` → `03:51 UTC`) in the `## Last Run` heading, but you accidentally change the pipe prefix count in the replacement string.

**How it happens:** The old_string matches the file's current content (say, one pipe `|## Last Run`). But the new_string uses the inflated pipe count from read_file's display. Instead of `|## Last Run (03:51 UTC)`, the new_string says `||## Last Run (03:51 UTC)` — adding an extra pipe.

**Why it's insidious:** The diff looks correct (timestamp changed), and `patch()` succeeds. But you've silently added a pipe. The next cron run is now operating on a different format than expected. This propagates format drift over successive runs — each cron that tries a "timestamp only" patch may push the pipe count up or down by 1.

**Prevention — verify before patching:**

```bash
sed -n '103p' /root/obsidian-vault/.../linkedin-dm-setter-tracking.md | cat -A
# Shows the ACTUAL byte content: e.g. `||## Last Run (2026-06-08 03:48 UTC)$`
# Two pipes, as seen by the shell, not by read_file
```

Use the shell's `cat -A` to confirm the actual pipe prefix before writing any tracking doc patch. The read_file display is unreliable for pipe-count-sensitive edits.

**Safer approach: update only the timestamp portion via patch**

Instead of replacing the entire heading line, match only the timestamp substring:

```
old_string="03:48 UTC"
new_string="03:51 UTC"
path=tracking_doc_path
```

This avoids touching the pipe prefix entirely. Only works when the timestamp is unique in the file (true for single `## Last Run` sections).

**Worst-case recovery:** If you inject extra pipes, run a second patch in the same session to strip them back. Use `cat -A` to verify before/after.

## When It Happened

First observed during the 2026-06-08 02:23 UTC cron session. The tracking doc had
a `## Last Run` section in both pipe-surrounded and clean markdown formats after an
incomplete cleanup:
- Line 103: clean markdown version (newly patched)
- Lines 104-114: pipe-surrounded version (old, still present)

The pipe-wrapped version was invisible to the initial `read_file(offset=95, limit=25)`
because the offset/limit view only showed the clean version. The full file read at
`offset=1` revealed the pipe content.

## The `read_file` display-ambiguity bug (2026-06-08 03:18 UTC session)

This session confirmed the new pitfall: even when the file has single-pipe content (`|## Last Run`), the `read_file` display of `103||## Last Run` makes it look like double-pipe content. The agent patched with wrong pipe counts, produced artifacts, and had to fix in a second pass. This is now documented in the `read_file Display Ambiguity` section above.
