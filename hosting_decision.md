# Final decision for user's no-card hosting request (Aug 2026)

## Verified facts (with sources)
- Render free tier blocks outbound SMTP ports 25/465/587 since Sep 26 2025. Source: https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports
- Koyeb blocks outbound port 25. Source: https://www.koyeb.com/docs/faqs/general ("We block all outbound traffic on port 25... consider port 587")
- Fly.io free tier gone; card required; user's account locked by fraud check (screenshot showed red banner).
- AWS/GCP/Azure: port 25 blocked, exemption forms rarely approved.
- Koyeb free tier: 1 service, 0.1 vCPU, 512MB RAM, Docker from GitHub, NO credit card. Source: https://snapdeploy.dev/blog/free-docker-hosting-2026-platforms-compared
- Koyeb deploy flow: sign up with GitHub → New Service → GitHub repo + Dockerfile → deploy. Regions incl. Mumbai (bom).

## Recommended path for user (communicated already)
- Option A: Koyeb free, DNS-only validation mode (no SMTP probe) — works today, $0, no card.
- Option B: ~€3/mo Hetzner/Aeza VPS for full SMTP probing later.
- Option C: Oracle Cloud Always Free (24GB, port 25 open) but requires debit/credit card at signup.

## What I'm building now
1. Add DNS-only mode to validator: env VALIDATOR_MODE=dns (skip SMTP probe; verdicts become valid=MX exists+syntax ok, invalid=no MX/bad syntax). core.py needs a mode check around SMTP stage. Keep catch_all detection off in dns mode (impossible without SMTP).
2. Dockerfile + Koyeb-specific docs (koyeb.md) — GitHub deploy, Mumbai region, secrets VALIDATOR_MODE=dns, VALIDATOR_SENDER_DOMAIN, VALIDATOR_API_TOKEN.
3. Update DEPLOY-STEP-BY-STEP.md to point to Koyeb as primary path; keep Fly docs as appendix.
4. n8n JS files unchanged (they only care about verdict mapping, which stays compatible: valid→deliverable, invalid→undeliverable, risky only possible in full mode).

## n8n node mapping reminder (from earlier analysis, saved in /home/ubuntu/integration-analysis.md)
- Agent2: Verify Emails → n8n/agent2-verify-emails-full.js
- Agent4: Stamp Today / Stamp Today All / Prep Resend / Prep Resend Each / Verify Digest Drafts → n8n/agent4-stamp-today-full.js
- Agent6: Verify Alt Email → n8n/agent6-verify-alt-full.js
- Contract: verdict valid→deliverable, invalid/disposable→undeliverable, risky/unknown→unknown. IF nodes untouched.

## Project files (in /home/ubuntu/email-validator/)
validator/{core,dnscheck,smtpcheck,reputation,wordlists,__init__}.py, verify.py, server.py (FastAPI: GET /verify?email=, POST /verify-batch, GET /health), Dockerfile, fly.toml, GUIDE.md, N8N-MIGRATION.md, DEPLOY-STEP-BY-STEP.md, n8n/*.js, test_integration.py (8/8 pass), email-validator.service, requirements.txt, data/{disposable,rolebased}.txt
