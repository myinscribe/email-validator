# Deploy the Validator on Koyeb (Free, No Credit Card)

This is the primary deployment path now. Fly.io is out (card + account lock), Render blocks SMTP ports on the free tier [1], and Koyeb blocks port 25 [2] — so this guide runs the validator in **DNS-only mode**: full syntax checks, MX existence verification, disposable-email detection (8,200+ domains), role-based address detection, and sender reputation checks. The only thing DNS-only mode skips is the individual mailbox probe — the part that distinguishes alice@ from bob@ on the same domain. That gap is covered by your existing Agent 6 bounce handler, which finds and verifies alt emails when something bounces.

## What DNS-only mode still catches

| Check | Still works? | Notes |
|---|---|---|
| Syntax validation | Yes | Catches typos, junk, malformed addresses |
| MX existence | Yes | Domains with no mail server → undeliverable |
| Disposable emails | Yes | 8,200+ temp-mail domains, auto-detectable |
| Role-based addresses | Yes | 1,000+ prefixes like info@/admin@ |
| Free provider detection | Yes | Flags gmail/outlook/yahoo etc. |
| Sender reputation (DNSBL) | Yes | Checks your IP vs Spamhaus/SORBS |
| Individual mailbox probe | No | Needs port 25 — unavailable on free PaaS |
| Catch-all detection | No | Also needs port 25 |

The verdict contract for n8n stays identical: `valid` → deliverable, `invalid`/`disposable` → undeliverable, so your 7 Code node replacements and all IF gates work unchanged.

## Step-by-step

### 1. Push the project to GitHub

You already connected GitHub to Fly — the same account works here.

1. Create a new repo on GitHub, e.g. `email-validator`.
2. Add the `email-validator` folder contents to it (everything: `Dockerfile`, `server.py`, `validator/`, `data/`, `n8n/`, ignore `__pycache__` if present).
3. Push.

### 2. Deploy on Koyeb

1. Sign up at [koyeb.com](https://www.koyeb.com) with your **GitHub account** (no card required).
2. Click **Create** → **App** → **Service**.
3. Deployment method: choose **GitHub** → select your `email-validator` repo and the main branch.
4. Builder: **Dockerfile** (Koyeb auto-detects it).
5. Name the service `email-validator` and the app whatever you like.
6. Expand **Environment Variables** and set:
   ```
   VALIDATOR_MODE=dns
   VALIDATOR_SENDER_DOMAIN=your-outreach-domain.com
   VALIDATOR_DELAY=0.5
   ```
   (Delay can be low — no SMTP probes happen in dns mode, so speed is fine.)
7. Region: **Mumbai (bom)** — lowest latency from India, and where your n8n Cloud traffic will come from.
8. Click **Deploy**. First build takes 3–5 minutes.

When it finishes you get a URL like `https://email-validator-a1b2c3.koyeb.app`.

### 3. Test it

Open in any browser:

```
https://email-validator-a1b2c3.koyeb.app/verify?email=scottbrady91@gmail.com
```

Expect:

```json
{
  "email": "scottbrady91@gmail.com",
  "verdict": "valid",
  "safe_to_send": true,
  "score": 100,
  "mx": "gmail-smtp-in.l.google.com",
  "smtp_detail": "dns-only mode: mailbox not probed"
}
```

A dead address like `user@no-such-domain.xyz` should return `verdict: "invalid"` with `mx_error` / `no mail server` detail.

### 4. Wire into n8n (unchanged from before)

Paste the same JS files into the same 7 Code nodes, and set at the top of each:

```js
const VALIDATOR_URL = "https://email-validator-a1b2c3.koyeb.app";
const VALIDATOR_TOKEN = "";   // leave empty if you didn't set VALIDATOR_API_TOKEN
```

Pilot with **Agent 4 → Stamp Today** first, check Supabase `verify_result`, then roll out.

## Upgrading to full SMTP mode later ($0 extra → ₹250/mo)

Because the mode is a single environment variable, upgrading is trivial: when you get a VPS with port 25 open (Hetzner CX11 ≈ €3.39/mo, or Oracle Cloud Always Free if you have a debit card), deploy the same repo with `VALIDATOR_MODE=full` and point your n8n nodes at the new URL. No code changes anywhere — the JS and workflows are mode-agnostic.

## Keeping the wordlists fresh

The disposable list is bundled, but new temp-mail domains appear weekly. On Koyeb, redeploy monthly: pull the latest list from [disposable-email-domains on GitHub](https://github.com/disposable-email-domains/disposable-email-domains), replace `data/disposable.txt`, commit, and Koyeb auto-rebuilds.

## References

[1]: https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports "Render: Free web services will no longer allow outbound traffic to SMTP ports"
[2]: https://www.koyeb.com/docs/faqs/general "Koyeb FAQ: Does Koyeb block any ports?"

- [Render SMTP block announcement][1]
- [Koyeb port-blocking FAQ][2]
