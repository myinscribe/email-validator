# n8n Migration Guide — Replacing Abstract API in Your 8-Agent Outreach System

This guide is tailored to your exact setup: the ProspectHunter → ContactEnrichment → EmailWriter → DailyDigest&Sender → ReplyTracker → BounceHandler → Follow-upSequencer → FocusedLeads pipeline, with Supabase as the data layer, Gmail for sending, and webhooks for approvals.

## What I found in your workflows

Abstract is used in **7 Code nodes across 3 agents** (Agents 1, 3, 5, 7 and 8 never touch it). Every node uses the same `verifyEmail()` helper hitting `emailreputation.abstractapi.com`, with workflow-staticData caching (30 days), key cooldown on quota/auth errors, and a contract where results are `deliverable` / `undeliverable` / `unknown`.

| Agent | Node | Input it verifies | Output fields it sets |
|---|---|---|---|
| 2: ContactEnrichment | Verify Emails (AbstractAPI) | `email_candidates[].email` | `final_email`, `email_valid_out`, `email_status_out`, `candidates[].verify_status` |
| 4: DailyDigest&Sender | Stamp Today | `to_email` | `verify_result`, `sender_b`, `today`, fixes name placeholders |
| 4: DailyDigest&Sender | Stamp Today All | `to_email` (pending drafts) | same |
| 4: DailyDigest&Sender | Prep Resend | `alt_email_found \|\| to_email` | `verify_result`, `To_Email`, `today` |
| 4: DailyDigest&Sender | Prep Resend Each | same as Prep Resend | same |
| 4: DailyDigest&Sender | Verify Digest Drafts | `to_email` (max 5) | `verify_result` |
| 6: BounceHandler | Verify Alt Email (AbstractAPI) | `primary_alt_email`, `alt_contact_email` | `best_email`, `alt_verify_status` |

Your downstream IF nodes ("Email Verified?", "Quota Exhausted?", "Digest: Verified?") check `verify_result === 'deliverable'` and look for `quota_exhausted`. The replacement keeps the deliverable/undeliverable/unknown contract **exactly**, so none of your IF gates or Supabase mark-nodes need changes.

## Migration in 3 steps

### Step 1 — Deploy the validator server

Your validator must live somewhere your n8n Cloud instance can reach. Options, cheapest first:

| Option | Cost | Notes |
|---|---|---|
| Cheap VPS (Hetzner, DigitalOcean) | ~$4–5/mo | Recommended; also where your self-hosted n8n will go later — just run both on one box |
| Fly.io | free tier / ~$2/mo | `fly deploy` one-liner, auto-scaling |
| Railway | free tier / ~$5/mo | Push GitHub repo, done |
| Alongside self-hosted n8n (later) | $0 extra | Same machine, `http://localhost:8999` |

On the target server:

```bash
sudo pip3 install dnspython fastapi uvicorn
cd email-validator
# port 25 must be open outbound — test first:
nc -zv mx.gmail.com 25
# then run
VALIDATOR_SENDER_DOMAIN=your-outreach-domain.com \
VALIDATOR_DELAY=0.8 \
VALIDATOR_API_TOKEN=$(openssl rand -hex 16) \
nohup uvicorn server:app --host 0.0.0.0 --port 8999 &
```

For systemd persistence, copy `email-validator.service` from the project and follow GUIDE.md. Save the token and HTTPS URL.

### Step 2 — Replace the JS in each of the 7 Code nodes

Open each Code node, delete the **entire contents**, and paste two pieces:

1. The **config block** (first ~10 lines of `n8n/verify-email-helper.js`), with your URL and token
2. The **helper block** (everything from `const __sd = $getWorkflowStaticData('global')` downward)

The file `n8n/verify-email-helper.js` contains both blocks clearly separated.

### Step 3 — Node-by-node wiring (what changes per node)

**Agent 2 — Verify Emails (AbstractAPI).** Paste the helper at the top. Then change exactly one line in the `verifyEmail` loop: your current code maps Abstract status directly — remove the lines that read `res.body.email_deliverability.status` (they're replaced by the helper's `mapVerdict`). Keep the rest of the node **unchanged**: the candidate loop, the `deliverable`/`unknown` pick logic, the quota path — the helper can no longer return `quota_exhausted`, so that branch just never fires (harmless to leave).

Actually simpler: the helper is a 1:1 drop-in. Replace only the `verifyEmail = async (email) => { ... }` function definition (lines ~13–49 of your current node) with the helper's `verifyEmail`, keeping your surrounding `processItem` and item-loop code intact.

**Agent 4 — Stamp Today / Stamp Today All / Prep Resend / Prep Resend Each.** Same: replace the `verifyEmail` function definition only. The `fixPH` placeholder fix, `sender_b` hash, `today` stamp, and `To_Email` logic are untouched. Your "Quota Exhausted?" IF nodes will now never trigger — that's fine, the server has no quota; optionally repoint those branches to your error-notifier Gmail node so you're alerted if the validator goes down (all results would read `unknown` and sends would be blocked, which is the safe failure mode).

**Agent 4 — Verify Digest Drafts.** Same replacement. Note your reduced-retries version (2 attempts, 4s timeout) — the helper's 3 attempts / 12s timeout is fine here, but keep your `items.slice(0, 5)` limiter to stay under the 60s n8n timeout.

**Agent 6 — Verify Alt Email (AbstractAPI).** Same replacement. The `alt_unverified` quota branch never fires; `alt_unknown` covers transient failures. Keep `primary_alt_email`/`alt_contact_email` loop unchanged.

## Contract mapping (why your IF nodes need zero changes)

| Validator verdict | Status written to Supabase/fields | Your IF node sees |
|---|---|---|
| `valid` | `deliverable` | Email Verified? ✅ passes |
| `invalid` | `undeliverable` | → Mark Verify-Failed Log/Prospect |
| `disposable` | `undeliverable` | → removed (correct: temp-mail should never be sent) |
| `risky` (catch-all) | `unknown` | treated like Abstract's unknown — sent only if no better option |
| `unknown` / network error | `unknown` | fallback path unchanged |

One behavioral upgrade you get for free: your current setup sends `unknown` emails when quota is exhausted (best-effort). The validator has no quota, so `unknown` now only means "genuinely couldn't verify" — fewer blind sends.

## n8n Cloud vs self-hosted

On **n8n Cloud** now: validator runs on the external VPS, called over HTTPS. Works exactly as-is.

When you **self-host n8n** later: run the validator on the same machine and switch `VALIDATOR_URL` to `http://localhost:8999`. Even better, point everything at your own validator from day one — the one-time deploy cost is trivial, and you're never dependent on Abstract's free tier expiring again.

## Recommended settings for your volume

Based on your triggers (Agent 2 every 3h, Agent 4 daily 10:30, Agent 6 hourly + 3h sweep), you likely verify roughly 20–100 addresses/day. At the default `VALIDATOR_DELAY=0.8s`, that's under 2 minutes of probing daily — far below anything that would get an IP flagged. Keep the default delay; do not set it below 0.5s.

## Testing before going live

1. Paste the helper into **one** node first (e.g., Agent 4 → Stamp Today) and run that workflow manually
2. Check a Supabase outreach record: `verify_result` should read `deliverable` or `undeliverable` (never `quota_exhausted` again)
3. Roll out to the remaining 6 nodes once confirmed

## Files reference

| File | Role |
|---|---|
| `n8n/verify-email-helper.js` | The drop-in JS — paste into all 7 Code nodes |
| `GUIDE.md` | Server setup, systemd, safety rules |
| `README.md` | Project overview |
| `server.py` + `validator/` | The validator itself |
| `test_integration.py` | Test suite (8/8 passing) |
