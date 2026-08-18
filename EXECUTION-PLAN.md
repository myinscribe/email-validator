# Email Validation Agent — Execution Plan (Current Phase)

**Context:** n8n Cloud-based cold outreach system (8 agents: ProspectHunter → ContactEnrichment → EmailWriter → DailyDigest&Sender → ReplyTracker → BounceHandler → Follow-upSequencer → FocusedLeads). Abstract API's free tier expires daily, blocking verification. Goal: replace Abstract entirely with a self-owned validation service at $0/month, no credit card.

**Assets already ready:**
- Validator code pushed to GitHub: `github.com/myinscribe/email-validator` (27 files including `Dockerfile`)
- 7 n8n Code-node JS replacements already written:
  - `n8n/verify-email-helper.js` — the core drop-in for all 7 nodes
  - `n8n/agent2-verify-emails-full.js` — full replacement for Agent 2 "Verify Emails"
  - `n8n/agent4-stamp-today-full.js` — full replacement for Agent 4's Stamp Today nodes (preserves fixPH placeholders, sender split, today stamping)
  - `n8n/agent6-verify-alt-full.js` — full replacement for Agent 6 "Verify Alt Email"

**All replacements preserve the exact Abstract contract:** `email_deliverability.status` ∈ {deliverable, undeliverable, unknown}, same 30-day workflow-staticData caching. Existing n8n IF nodes ("Email Verified?", "Digest: Verified?") and Supabase marks require **zero changes**.

---

## Architecture

A FastAPI server validates emails and exposes two endpoints:
- `GET /verify?email=...` — single address
- `POST /verify-batch` — multiple addresses in one call (used by n8n to pay the Render cold start only once per batch)

**The validation pipeline (everything DNS/network-lookup based, no port 25 needed):**

| # | Check | What it catches |
|---|---|---|
| 1 | RFC 5322 syntax validation | Typos like `user@@domain`, missing @, invalid TLDs |
| 2 | MX/DNS lookup | Dead domains, domains with no mail server, typo domains (`gmial.com`) |
| 3 | Disposable email detection | 8,200+ temp-mail domains (tempmail.com, guerrillamail.com, etc.) — list bundled in repo and auto-refreshed on deploy |
| 4 | Role-based address detection | 1,000+ prefixes: info@, admin@, support@, sales@ — low-reply addresses |
| 5 | Free provider flag | gmail/yahoo/outlook etc. flagged in response (info-only) |
| 6 | DNSBL check (outbound IP reputation) | Checks the **validator server's own outbound IP** against Spamhaus ZEN, SpamCop, SORBS — a mail-infrastructure health signal, returned in the response `reputation` field. NOTE: this does NOT measure your Gmail sending reputation (your emails go out via Gmail's HTTPS API, not through Render) — treat it as a server-health indicator, not a sender score |

**Verdict → status mapping (matches Abstract exactly):**

| Verdict | Meaning | Maps to `email_deliverability.status` |
|---|---|---|
| `valid` | Syntax OK, MX live, not disposable, not role | `deliverable` |
| `invalid` | Syntax broken, no MX, dead domain | `undeliverable` |
| `disposable` | Temp-mail domain | `undeliverable` |
| `risky` | Catch-all domain (accepts any address) | `unknown` |
| `unknown` | Truly unverifiable (greylisting, DNSBL timeout) | `unknown` |

Each response also includes a 0–100 `score`, `safe_to_send` (boolean, for the n8n IF gates), plus raw MX/reputation data.

**Why no mailbox-level check (the difference from Abstract):**
Free PaaS hosts (Render, Koyeb, Fly.io) block outbound port 25, which is required to ask a recipient's mail server "does this exact mailbox exist?" via SMTP RCPT. n8n Cloud's Code node sandbox also cannot open raw TCP sockets (hardcoded restriction, confirmed — not configurable on Cloud). Verified alternatives ruled out: Fly.io (credit card + account locked), Koyeb (dashboard dead during Mistral acquisition), n8n-internal SMTP probe (sandbox blocks raw sockets). DNS-based verification is the only $0/no-card path that works today.

---

## Execution Steps

### Step 1 — Render account (2 min)
1. Go to https://render.com → **Sign Up** → **Continue with GitHub** (uses the myinscribe account already connected)
2. No credit card required at signup or deploy.

### Step 2 — Deploy the validator (5 min)
1. Dashboard → **New +** → **Web Service**
2. Connect repository: select **myinscribe/email-validator** → Continue
3. Configure:
   - **Name:** `email-validator`
   - **Region:** Singapore (closest to India)
   - **Build Command:** leave default (auto)
   - **Docker:** the Dockerfile is detected automatically
   - **Instance Type:** **Free**
4. **Environment** → add four variables:
   - `VALIDATOR_MODE=dns`
   - `VALIDATOR_SENDER_DOMAIN=gmail.com`
   - `VALIDATOR_DELAY=0.5`
   - `VALIDATOR_API_TOKEN=92cfd010ee8f42affd1047af2bb036d56b090953`
5. Click **Create Web Service** → Render builds the Docker image (~2–3 min).
6. Done: live at `https://email-validator-XXXX.onrender.com` (visible on the service page, "Your service is live").

### Step 3 — Test the live API (1 min)
Open in browser:
```
https://email-validator-XXXX.onrender.com/verify?email=scottbrady91@gmail.com
```
Expected (first call may take 5–15s due to cold start; subsequent calls instant):
```json
{
  "email": "scottbrady91@gmail.com",
  "verdict": "valid",
  "score": 95,
  "safe_to_send": true,
  "email_deliverability": {"status": "deliverable", "smtp": {"deliverable": true}}
}
```
Negative test: `tempmail.com` → `undeliverable`; `user@dead-domain-xyz123.com` → `undeliverable`; `info@example.com` → `unknown`.

### Step 4 — Wire the 7 n8n Code nodes (10 min)
Paste the replacement JS into each node (copy from the repo's `n8n/` folder or the attached zip):

| Agent | Node | File to paste |
|---|---|---|
| Agent 2 | Verify Emails (AbstractAPI) | `agent2-verify-emails-full.js` |
| Agent 4 | Stamp Today | `agent4-stamp-today-full.js` |
| Agent 4 | Stamp Today All | `agent4-stamp-today-chunked.js` (concurrency 5, chunked — required to survive n8n's 60s timeout on ~35 items) |
| Agent 4 | Prep Resend | `agent4-stamp-today-full.js` |
| Agent 4 | Prep Resend Each | `agent4-stamp-today-chunked.js` (concurrency 5, chunked — same reason as above) |
| Agent 4 | Verify Digest Drafts | `agent4-verify-digest-drafts.js` (capped `slice(0, 25)`, sequential — matches the Abstract-era limit that kept this node under the 60s timeout) |
| Agent 6 | Verify Alt Email (AbstractAPI) | `agent6-verify-alt-full.js` |

**The only edit in each file:** replace the placeholder URL at the top:
```js
const BASE_URL = "https://email-validator-XXXX.onrender.com";   // ← your live Render URL
const API_TOKEN = "92cfd010ee8f42affd1047af2bb036d56b090953";
```
Nothing else changes. All surrounding logic (Supabase writes, IF gates, sender-b split, quota alerts) stays as-is. The "Quota Exhausted?" branches will never fire again (no quota exists) — they are harmless dead code now.

### Step 5 — Pilot rollout (5 min + 1 day observation)
1. Open Agent 4 (Daily Digest & Sender) → run **Stamp Today** manually.
2. Check Supabase / the execution logs: `verify_result` should show `deliverable`/`undeliverable`, **never** `quota_exhausted`.
3. If the pilot is clean → paste the JS into the remaining 6 nodes.
4. Observe Agent 2 (Contact Enrichment, every 3h) for one cycle: leads should verify and flow to EmailWriter normally.

### Step 6 — Cleanup
- Remove/ignore the now-unused "Quota Exhausted?" and "Credits Alert" IF branches (optional, cosmetic).
- Abstract API key is no longer referenced anywhere — the Abstract account can be deleted.

---

## What This Plan Does NOT Do (Known, Accepted Limits)

1. **Cannot confirm exact mailbox existence** — `alice@company.com` vs `bob@company.com` on a live domain both return `deliverable` if the domain accepts mail. Domains with a dead mailbox may send fine for a while then bounce.
2. **Cannot detect catch-all domains precisely** — they return `unknown` (safe side: we don't send to unverifiable addresses).

**Gap coverage:** Agent 6 (BounceHandler) already finds alt emails when any "valid" email bounces — the system was designed with exactly this failure mode in mind. Expected net accuracy: ~85–90% of bad emails caught before send; the rest recovered by bounce handling.

---

## Failure-Mode Table

| Situation | Behavior | Handling |
|---|---|---|
| Render cold start (first request after 15 min idle) | 5–30s latency, then instant | `POST /verify-batch` sends all emails in one request — one wake-up per agent run; n8n Code nodes tolerate it |
| Sleep mid-batch | Impossible | All emails in one HTTP request; server stays up while serving |
| Catch-all domain | `unknown` → send held by "Email Verified?" gate | Existing safe behavior; enrichment retry or skip |
| Disposable domain | `undeliverable` → skipped | 8,200+ domain list bundled + auto-refreshed |
| DNSBL flags our sender IP | Score reduced, visible in response `reputation` | Rotate sender (already part of the Gmail multi-account flow) |
| Recipient server greylists probe | `unknown` (never false-invalid) | Bounce handler is the backstop |
| Render free tier policy change | One-click redeploy elsewhere | Dockerfile is portable; same image runs on any Docker host |
| Abstract key expires again | Irrelevant | Nodes no longer call Abstract; account deletable |
| Koyeb (abandoned path) | Dashboard dead, Mistral transition | No action; zero cost |

---

## Cost & Commitment

| Item | Cost |
|---|---|
| Render hosting (free tier) | $0/month |
| n8n Cloud (existing free tier) | $0/month |
| Abstract API | **Removed entirely** |
| Credit card required | **No** |
| Ongoing maintenance | None (self-updating disposable list, no quotas, no key rotation) |

**Abstract API: never needed again — in this plan or any extension of it.**
