# False Positive Acceptance — 2026-06-08

## Symptoms
- Draft #50 (Ivan La Rosa) appeared on Telegram as a stage-1 opener for an unconnected lead
- Lead was SECOND_DEGREE when verified via Unipile profile endpoint
- Acceptance detector had promoted him to stage 1 and generated a draft

## Root Cause
`run_acceptance_detector.py` checked `/users/relations` (returns ALL relationships at any distance) against a known-IDs snapshot. Any new ID in the full relations list matching a tracked lead was treated as an "acceptance" — no `network_distance` verification.

The detector never called `/users/{public_id}` to confirm `network_distance == 'FIRST_DEGREE'` before promoting.

## Why It Happened
The `/users/relations` endpoint can return profiles at SECOND_DEGREE or pending-invite status. A blank connection request was sent to Ivan via `/users/invite`, which succeeded (the invite was sent), but Ivan never accepted. His profile remained SECOND_DEGREE. On the next detector run, he appeared in the relations delta (new since the previous snapshot), and was promoted.

## Fix Applied
Added direct profile verification before promotion in `check_acceptances()`:

```python
verify_res = api.request('GET', f'/users/{pub_id}', {'account_id': account_id})
verify_data = verify_res.get('data') or {}
if verify_data.get('network_distance') != 'FIRST_DEGREE':
    print(f"  SKIP: {lead['full_name']} is {verify_data.get('network_distance')} (not FIRST_DEGREE)")
    continue
```

Also added the same check to the skill documentation as Stage Management Rule #7.

## Verification
All 5 leads at stage 1+ were batch-checked. Only Ivan was SECOND_DEGREE. He was reverted to stage 0, his draft was rejected, and no false DMs were sent (the approval gate caught it).

## Remaining Risk
The `connected_at` field is still ambiguous (set on send vs set on accept). If another script or future change reads `connected_at` as "accepted", it will produce the same false positive pattern. The definitive check is always the profile endpoint.
