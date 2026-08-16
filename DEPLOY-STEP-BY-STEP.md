# Step-by-Step: Get Your Email Validation Agent Live (Fly.io Free Tier + n8n Cloud)

This guide takes you from zero to fully working: the validator running on Fly.io's free tier at $0/month, wired into your 8-agent n8n system. Total time: ~25 minutes.

## Overview of what we're doing

| Step | What | Time |
|---|---|---|
| 1 | Install the Fly CLI + sign up (one time) | 5 min |
| 2 | Deploy the validator to Fly.io | 10 min |
| 3 | Test the live API | 2 min |
| 4 | Paste the JS into your 7 n8n Code nodes | 5 min |
| 5 | Pilot-run and confirm in Supabase | 3 min |

---

## Step 1 — Sign up for Fly.io and install the CLI

1. Go to [fly.io](https://fly.io) → **Get Started** → sign up with email or GitHub. No credit card is strictly required for the free allowance.
2. Install the CLI on your computer:

   **Windows (PowerShell):**
   ```powershell
   iwr https://fly.io/install.ps1 -useb | iex
   ```

   **Mac:**
   ```bash
   curl -L https://fly.io/install.sh | sh
   ```

   **Linux:**
   ```bash
   curl -L https://fly.io/install.sh | sh
   ```

3. Log in from your terminal:
   ```bash
   fly auth login
   ```
   (opens a browser to authorize)

> If the install command fails on Windows, download the installer from [fly.io/docs/hands-on/install-flyctl](https://fly.io/docs/hands-on/install-flyctl/).

## Step 2 — Deploy the validator

The project folder you already have contains everything needed: `Dockerfile`, `fly.toml`, `server.py`, and the `validator/` package.

1. **Unzip the project** somewhere on your computer, e.g. `C:\projects\email-validator`.
2. **Open a terminal** and `cd` into that folder.
3. **Create the Fly app** (the name must be unique — yours might differ from "email-validator" if taken):
   ```bash
   fly launch --no-deploy
   ```
   This generates/reuses `fly.toml`. If it asks about a name, accept or type `my-email-validator-2026`.
4. **Deploy:**
   ```bash
   fly deploy
   ```
   The first deploy takes 3–5 minutes (building the image). Subsequent deploys are under a minute.
5. **Set your secrets** (the outbound domain you send outreach from — this is important for reputation):
   ```bash
   fly secrets set VALIDATOR_SENDER_DOMAIN=your-outreach-domain.com
   ```
   Optional — lock the API with a token (recommended):
   ```bash
   fly secrets set VALIDATOR_API_TOKEN=$(flyctl tokens create --read-only 2>/dev/null || openssl rand -hex 16)
   ```
   If `openssl` isn't on your machine (Windows), just pick any long random string yourself and use it in the next step.
6. **Get your live URL:**
   ```bash
   fly status
   ```
   You'll see something like `Hostname = my-email-validator-2026.fly.dev` — note it down. Your API endpoint is:
   ```
   https://my-email-validator-2026.fly.dev
   ```

> Fly's free machines auto-stop when idle and restart on the next request (cold start ~10–30s). For your volume (~20–100 checks/day) this is fine — the only effect is the first verification of each n8n run takes a few seconds longer.

## Step 3 — Test the live API

From any browser or terminal:

```bash
curl "https://my-email-validator-2026.fly.dev/verify?email=scottbrady91@gmail.com"
```

You should get JSON like:

```json
{
  "email": "scottbrady91@gmail.com",
  "verdict": "valid",
  "safe_to_send": true,
  "score": 100,
  "disposable": false,
  "role_based": false,
  "sender_reputation": { "verdict": "clean", "client_ip": "..." }
}
```

If the **first** request takes ~20s, that's the cold start waking the machine. The **second** request is instant. If it returns `unknown` with a note about SMTP, that means outbound port 25 is blocked by Fly's network for that machine type — see the troubleshooting section.

You can also open `https://my-email-validator-2026.fly.dev` in a browser — there's a small web UI for one-off checks.

## Step 4 — Wire it into your n8n agents

Open n8n Cloud → your workflow → the Code node → delete everything → paste the replacement file.

| n8n node | Paste this file (from `n8n/` folder) |
|---|---|
| Agent 2: Verify Emails (AbstractAPI) | `agent2-verify-emails-full.js` |
| Agent 4: Stamp Today | `agent4-stamp-today-full.js` |
| Agent 4: Stamp Today All | same as Stamp Today |
| Agent 4: Prep Resend | same as Stamp Today |
| Agent 4: Prep Resend Each | same as Stamp Today |
| Agent 4: Verify Digest Drafts | `agent4-stamp-today-full.js` |
| Agent 6: Verify Alt Email (AbstractAPI) | `agent6-verify-alt-full.js` |

In every pasted file, edit the two config lines at the top:

```js
const VALIDATOR_URL = "https://my-email-validator-2026.fly.dev";  // your Fly URL
const VALIDATOR_TOKEN = "paste-your-token-here";                   // only if you set VALIDATOR_API_TOKEN
```

**Pilot strategy:** paste it into **Agent 4 → Stamp Today** first (it's the most-used gate). Run that workflow manually and check the Supabase outreach log — `verify_result` should read `deliverable` or `undeliverable` (and never `quota_exhausted` again). Once confirmed, roll out to the other 6 nodes.

## Step 5 — Confirm it's working end-to-end

1. **Trigger Agent 2** (or wait for its next 3-hour run). In Supabase `prospect_emails`, the chosen `final_email` should now have `email_status_out = 'verified_deliverable'` — verified by your own agent.
2. **Trigger Agent 4's digest**. Drafts for bad addresses get `verify_result = 'undeliverable'` and are caught by your existing "Email Verified?" gate — same as before, but with no quota limits.
3. **Check the web UI** at your Fly URL once a week — it also shows your sender reputation, which is a free ongoing health check for your Gmail sending IP.

## Cost

**$0/month.** Fly.io's free allowance (3 shared-CPU VMs, 160GB outbound/month) is orders of magnitude above your needs (~20–100 API calls/day). n8n Cloud stays on your free plan. The only recurring action is the (optional) monthly `fly deploy` if you update the code — deploys are automatic whenever you run `fly deploy` again.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| First request always slow (20–30s) | Cold start of free machine | Normal; if intolerable later, add `fly scale count 1 --min-active 1` (costs ~$2/mo, machine never sleeps) |
| `verdict: "unknown"` with SMTP error | Fly blocked outbound port 25 for the region/machine | Set `VALIDATOR_REPUTATION=false` won't help — port 25 is the SMTP probe itself. Fly *does* allow outbound SMTP; if blocked, `fly launch` a different region (`bom`, `sin`, `hkg`) or switch to a Hetzner/OVH $4 VPS (same Dockerfile works anywhere: `docker run -p 8999:8999 email-validator`) |
| 401 Unauthorized from n8n | Token mismatch | Make sure `VALIDATOR_TOKEN` in the JS exactly matches the `VALIDATOR_API_TOKEN` secret |
| n8n "Request failed" errors | Validator machine asleep + n8n timeout too short | Increase the HTTP Request timeout to 60s in n8n (if you use the HTTP node path) — for the Code-node path the helper already retries 3× |
| `verdict: "valid"` but email still bounces later | Catch-all domain marked risky | Correct by design — Agent 6's bounce handler catches these and finds alt emails, exactly as before |

## Later: self-hosting both n8n and the validator

When you eventually self-host n8n (Oracle Cloud free ARM tier, or a $4-5/mo VPS), the validator moves with it trivially: install Docker, `docker run -p 8999:8999 email-validator`, and change the JS config to `http://localhost:8999`. Everything else stays identical.

## File reference in your zip

| File | Role |
|---|---|
| `Dockerfile` | Container image for Fly.io (or any Docker host) |
| `fly.toml` | Fly deployment config (region bom, auto-scaling, health check) |
| `DEPLOY-STEP-BY-STEP.md` | This document |
| `N8N-MIGRATION.md` | Node-by-node wiring details and contract mapping |
| `n8n/*.js` | The 4 paste-ready replacement scripts |
| `server.py` + `validator/` | The validator itself |
