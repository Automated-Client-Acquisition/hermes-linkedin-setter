# Unipile DSN & API Key Location

**IMPORTANT:** The Unipile credentials live in the `sdr` profile, NOT `linkedin-setter`.

## Location
```
/root/.hermes/profiles/sdr/.env
```

## Key Variables
```
UNIPILE_API_KEY=<53-char base64 key>
UNIPILE_BASE_URL=https://api13.unipile.com:14389/api/v1
```

## How linkedin-setter scripts access it
`unipile_client.py` (line 24-32) calls `load_env()` which reads from the `sdr` profile hardcoded default:
```python
DEFAULT_ENV = Path('/root/.hermes/profiles/sdr/.env')
```

This means linkedin-setter scripts import Unipile, which auto-loads the sdr .env. The linkedin-setter `.env` file contains its own vars (Telegram bot token, etc.) but Unipile credentials come from sdr.

## Two Unipile Accounts
| Account ID | Name | Daily Limit |
|-----------|------|-------------|
| ULqyubVUQFijEEczkgMycQ | Cedric (FR) | 20 |
| O1XcMLVeREiMULFu1zzaRQ | Cedric (US) | 20 |
| **Global total** | | **35** |

## Verified Endpoints (June 2026)
| Endpoint | Status | Use |
|----------|--------|-----|
| GET /accounts | 200 | List accounts |
| GET /users/relations | 200 | Connection list (sorted oldest-first) |
| GET /users/{public_id} | 200 | Profile lookup (network_distance field) |
| GET /users/invitations/sent | 404 | Does not work |
| GET /users/invitations | Empty | Does not work |
| POST /api/v1/webhooks | 201 | Webhook registration |
| POST /chats | 201 | Send DM |