# Email Validation Agent

A free, self-hosted replacement for paid email validation/reputation APIs (Abstract, Hunter, etc.). Validates email addresses and checks sender reputation with **no API keys and no per-request costs**, designed to plug into an n8n outreach workflow.

## What it checks

1. **Syntax** — RFC 5322-style validation
2. **DNS/MX** — mail server lookup with A-record fallback
3. **SMTP mailbox probe** — `HELO → MAIL FROM → RCPT TO`, response read without sending any email
4. **Catch-all detection** — flags domains that accept everything (verdict: `risky`)
5. **Disposable email detection** — 8,200+ temp-mail domains (auto-refreshed from GitHub)
6. **Role-based address detection** — info@, admin@, support@, etc. (1,000+ prefixes)
7. **Sender reputation** — DNSBL checks against Spamhaus ZEN, SpamCop, SORBS

## Quick start

```bash
sudo pip3 install -r requirements.txt
python3 verify.py emails.txt                # CLI, outputs CSV report
uvicorn server:app --host 0.0.0.0 --port 8999  # HTTP API for n8n
```

## Verdicts

| Verdict | Meaning | Action |
|---|---|---|
| `valid` | Mailbox confirmed via SMTP | Safe to send |
| `invalid` | Mailbox/domain rejected | Remove |
| `risky` | Catch-all domain, mailbox unconfirmed | Send sparingly (<20% of campaign) |
| `disposable` | Temporary email service | Remove |
| `unknown` | Server didn't answer definitively | Retry later / skip |

## n8n integration

See `GUIDE.md` for the full walkthrough. An importable n8n workflow is in `n8n/email-validator-workflow.json`. Endpoints:

- `GET /verify?email=foo@bar.com` — single address
- `POST /verify-batch` with `{"emails": [...]}` — bulk (up to 5,000)
- `GET /health` — health check

Set `VALIDATOR_SENDER_DOMAIN` to the domain you send outreach from, and `VALIDATOR_API_TOKEN` for optional Bearer auth.

## Important caveats

- Outbound **port 25 must be open** on your server (check with `nc -zv mx.example.com 25`)
- Keep the default 1s throttle; faster probing risks IP flags
- Don't run from a residential/dynamic IP
- Verify lists before campaigns, not inline on every send

## Testing

```bash
python3 test_integration.py   # 8/8 unit tests against a mock MX server
```
This line is added for testing the pull request.
This line is added for testing the import issue that has been found during the previous test.
