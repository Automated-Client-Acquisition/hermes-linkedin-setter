# Unipile Commenter API — Data Structure Reference

## Endpoint

```
GET /posts/{post_urn}/comments
```

Params: `account_id` (required), `limit` (max per page).

## Comment Object Structure

```python
{
  'object': 'Comment',
  'id': '7469750155169402880',  # Unipile comment ID (not URN)
  'post_id': '7469529508572991488',
  'post_urn': 'urn:li:activity:7469529508572991488',
  'date': '2026-06-08T14:00:18.240Z',
  'author': 'Benjamin S.',          # <-- NAME IS HERE (display name)
  'author_details': {
    'id': 'ACoAAAZ30SQBydOEJyZJYMcah7aSGxxnUPoYUP8',  # Unipile member ID
    'is_company': False,
    'headline': 'VP Sales @ Acme Corp',   # Only headline — NO name fields
    'profile_url': 'https://www.linkedin.com/in/benjamins',
    'network_distance': 'DISTANCE_3',
    'profile_picture_url': 'https://...',
  },
  'text': 'Great post!',
  'reaction_counter': 5,
  'reply_counter': 2,
}
```

## Quirks & Pitfalls

### 1. Name is NOT in `author_details`

The `author_details` dict contains `headline`, `profile_url`, `network_distance`, and `id` — but **no `name`, `first_name`, `last_name`, or `full_name`**.

The display name is only at the top level: `comment['author']`.

**Bug that hit production:** `discover_posts.py` originally referenced an undefined `name` variable (copy-paste artifact from user-profile code), producing `NameError: name 'name' is not defined`.

**Fix:**
```python
name = commenter.get('author') or ''  # Not details.get('name') — returns '' every time
if not name:
    skip
```

### 2. `profile_url` is a full URL, not a public_id

Extract the public_id:
```python
public_id = details.get('profile_url', '').split('/in/')[-1] if '/in/' in details.get('profile_url', '') else ''
```

### 3. Headline is the only scoring signal from author_details

For ICP scoring, the headline (`details.get('headline', '')`) is the sole text field on the author. The comment `text` (top level) contains the comment body — score for pain signals there.

### 4. Network distance values

- `'DISTANCE_1'` = 1st degree
- `'DISTANCE_2'` = 2nd degree
- `'DISTANCE_3'` = 3rd degree+
- `'OUT_OF_NETWORK'` = not reachable

### 5. No pagination cursor observed

The `limit` param controls page size. No `cursor` or `next` field has been observed in responses. If the post has more comments than `limit`, the response simply returns the first N with no pagination token. This means we only sample the most recent commenters.
