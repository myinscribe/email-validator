# Free Email Validation Agent — Setup & n8n Integration Guide

This agent does the same job as Abstract's Email Validation & Reputation API — syntax check, MX/DNS lookup, SMTP mailbox verification, catch-all detection, disposable email detection, role-based address detection, and sender reputation scoring — but it runs on your own server with **zero API keys and zero per-request costs**. It was built specifically to plug into your existing n8n outreach workflow.

## How it works (the technical core)

The validation pipeline mirrors what paid verifiers do, stage by stage:

| Stage | What it does | Cost |
|---|---|---|
| 1. Syntax | RFC 5322-style regex check | Free |
| 2. DNS/MX | `dnspython` MX lookup with RFC 5321 A-record fallback | Free |
| 3. SMTP probe | Connects to the recipient's MX, sends `HELO → MAIL FROM → RCPT TO`, reads the response, and disconnects **without sending any email body** | Free |
| 4. Catch-all detection | Probes a gibberish mailbox on the same domain; if the server accepts it too, the domain is a catch-all and the verdict is downgraded to "risky" | Free |
| 5. Risk flags | Checks against open-source disposable-domain and role-prefix lists (refreshed from GitHub at runtime) | Free |
| 6. Sender reputation | Checks your sending IP against Spamhaus ZEN, SpamCop, and SORBS via DNSBL lookups | Free |

Each address gets a verdict (`valid`, `invalid`, `risky`, `disposable`, `unknown`) plus a 0–100 confidence score and a `safe_to_send` boolean, shaped to match what Abstract returns so your downstream logic barely changes.

## What it returns

```json
{
  "email": "alice@example.com",
  "verdict": "valid",
  "safe_to_send": true,
  "score": 100,
  "catch_all": false,
  "smtp_code": 250,
  "smtp_detail": "",
  "syntax_ok": true,
  "mx": "mx.example.com",
  "mx_count": 2,
  "disposable": false,
  "role_based": false,
  "provider": null,
  "free_provider": false,
  "sender_reputation": { "verdict": "clean", "client_ip": "1.2.3.4" }
}
```

Verdict handling for your outreach flow: `valid` → send as normal. `risky` (catch-all) → send, but cap catch-alls at roughly 20% of any campaign. `disposable` → skip. `invalid` → remove permanently. `unknown` → retry later or skip for high-volume sends.

## Installation (one-time)

Run this on the same machine as your n8n instance (or any Linux box your n8n can reach — the HTTP API makes location irrelevant):

```bash
sudo pip3 install dnspython fastapi uvicorn
git clone <repo> email-validator && cd email-validator
```

Then start the API server:

```bash
VALIDATOR_SENDER_DOMAIN=your-outreach-domain.com \
  uvicorn server:app --host 0.0.0.0 --port 8999
```

`VALIDATOR_SENDER_DOMAIN` should be the domain you actually send outreach from (it appears in the SMTP handshake, and mail servers treat unknown sender domains more harshly). Optionally set `VALIDATOR_API_TOKEN=secret` to require Bearer auth on every request.

For production, run it behind systemd so it survives reboots (`systemctl` unit is included below).

## Two ways to use it from n8n

### Option A: HTTP Request node (recommended)

Import the pre-built workflow from `n8n/email-validator-workflow.json` (n8n → Import from file), then replace `YOUR_VALIDATOR_HOST` with your server's address. The workflow contains three ready-to-use pieces:

1. **Validate Email (HTTP Request)** — single-address check via `GET /verify?email=...`, one item in → one item out, so it slots straight into an existing loop over your lead list.
2. **Safe to Send? (IF node)** — routes `safe_to_send: true` items to your email-sending node and drops everything else.
3. **Validate Batch (Code)** — for big lists, POST all emails at once to `/verify-batch` in a single call (faster, fewer connections).

If your n8n runs in Docker and the validator runs on the host, use `host.docker.internal` as the hostname instead of `localhost`.

### Option B: Execute Command node (no API server needed)

If you don't want to run a separate server, n8n's **Execute Command** node can call the CLI directly:

```bash
echo "{{ $json.email }}" | python3 /path/to/email-validator/verify.py -
```

or batch mode:

```bash
python3 /path/to/email-validator/verify.py --delay 0.5 --output /tmp/report.csv emails.txt
```

This is simpler but slower for large lists and less ergonomic than the HTTP API.

## Safety rules — read before running at scale

This matters more for a DIY tool than for Abstract, because you control the volume:

**Port 25 must be open outbound.** Many VPS providers (DigitalOcean, Hetzner, some AWS setups) block port 25 by default. Test with `nc -zv mx.example.com 25` from your server. If blocked, your provider's support can usually lift it, or use a VPS where it's open (e.g., some Hetzner/DirectAdmin hosts). If port 25 is blocked, the script will return `unknown` for everything — it never guesses.

**Throttle.** The default 1-second delay between probes is deliberate. Going faster than ~2/sec against big providers (Gmail, Yahoo, Outlook) increases the chance of your IP being flagged or greylisted. The verifier is meant to clean a list **before** a campaign, not to run inline on every send.

**Don't run it from a residential/dynamic IP.** Your ISP's IP range is already on shared blocklists, and heavy MX-probing from it is the fastest way onto Spamhaus. Use your VPS/outreach-server IP, and the built-in reputation check will warn you if that IP is listed.

**Catch-alls will always look "valid."** This is a fundamental limitation of SMTP verification, not a bug — every paid verifier has the same blind spot. That's why catch-all domains are surfaced separately (`verdict: risky`, `catch_all: true`) instead of marked valid.

**Verify your sender domain's health first.** Your `sender_reputation` field in every response shows whether your outbound IP is on Spamhaus ZEN, SpamCop, or SORBS. If it ever shows `listed`, fix it before sending anything.

## Systemd unit (auto-start on boot)

```ini
[Unit]
Description=Email Validation Agent
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/email-validator
Environment="VALIDATOR_SENDER_DOMAIN=your-outreach-domain.com"
Environment="VALIDATOR_API_TOKEN=your-secret"
Environment="VALIDATOR_DELAY=1.0"
ExecStart=/usr/bin/python3 -m uvicorn server:app --host 0.0.0.0 --port 8999
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo cp email-validator.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now email-validator
```

## File map

| File | Purpose |
|---|---|
| `validator/core.py` | The pipeline: syntax → MX → SMTP → risk flags → verdict |
| `validator/smtpcheck.py` | SMTP handshake + catch-all detection |
| `validator/dnscheck.py` | MX lookup with A-record fallback |
| `validator/reputation.py` | DNSBL sender-reputation checks (Spamhaus ZEN, SpamCop, SORBS) |
| `validator/wordlists.py` | Disposable/role/provider lists, auto-refreshed from GitHub |
| `verify.py` | CLI: `python3 verify.py emails.txt` → CSV/JSON report |
| `server.py` | FastAPI HTTP wrapper for n8n |
| `test_smtp_server.py` + `test_integration.py` | Test suite with a mock MX server (8/8 passing) |
| `n8n/email-validator-workflow.json` | Importable n8n workflow |
| `GUIDE.md` | This document |

## References

The SMTP verification technique follows the standard described by Scott Brady [1], the 5-step verification pipeline used by commercial verifiers [2], and the public open-source disposable-domain and role-based-address lists [3] [4].

[1]: https://www.scottbrady.io/email-verification/python-email-verification-script "Scott Brady — Python Email Verification Script"
[2]: https://www.cleanlist.ai/glossary/email-verification "Cleanlist — Email Verification Guide"
[3]: https://github.com/disposable-email-domains/disposable-email-domains "disposable-email-domains blocklist"
[4]: https://github.com/mbalatsko/role-based-email-addresses-list "Role-based email address list"
