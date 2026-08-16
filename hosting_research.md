# Hosting research (no credit card, Docker, outbound SMTP port 25) — Aug 2026

## Hard blockers found
- **Fly.io**: free tier effectively dead; card required; user's account locked by fraud check. OUT.
- **Render**: free tier BLOCKS outbound SMTP ports 25/465/587 since Sep 26 2025 (official changelog). OUT for SMTP probing.
- **Koyeb**: official FAQ: "We block all outbound traffic on port 25... consider port 587." OUT for port-25 probing, BUT MX verification on port 25 is required for most domains (Gmail/Yahoo MX only listen on 25). So Koyeb free tier can't do SMTP verification reliably. OUT for this app's core function.
- **AWS/GCP/Azure free tiers**: block port 25 by default, exemption forms rarely approved. OUT.
- **Google Cloud Run**: requires billing account (card). OUT.
- **PythonAnywhere/Glitch/Replit**: no outbound 25. OUT.

## Remaining viable paths (no card)
1. **Oracle Cloud Always Free**: 2 ARM Ampere A1 cores, 24GB RAM, free forever; debit/credit card sometimes required for signup (India cards reported to work; "debit card" accepted in many regions). Port 25 NOT blocked by default on OCI compute (users report port 25 outbound works; some report needing support case but most say open). User may not have a card though.
2. **Cheap prepaid/zero-deposit VPS** — NOT free.
3. **Alternative approach: avoid port 25 entirely** — restructure the validator so that on hosts where 25 is blocked, the SMTP probe uses the MX server's STARTTLS on 25? No—still 25. Alternative: use 587 only where supported; most MX don't have 587.
4. **Hybrid approach**: DNS checks + syntax + disposable/role + reputation (all port-free) give a strong free validation; SMTP probe as optional upgrade when a 25-open server exists. This means even a Koyeb/Render deploy could give ~80% of Abstract's value.
5. **Use a free SMTP relay with 587 (e.g., Gmail SMTP relay)**? Not applicable — we probe recipient MXs, not our own sending.
6. **FreeVPS offers**: some Indian providers give small free VPS trials; unreliable.
7. **Oracle Cloud free tier signup**: requires debit or credit card in India per signup page. User said no card — blocker.

## Best recommendation for this user
- Primary: **Keep the full validator but host it where port 25 is open**. Realistically that means a cheap VPS ($2-4/mo Hetzner/Aeza/etc.) — not free, but the only reliable path for full SMTP verification.
- Free fallback: deploy a **reduced-capability validator on Koyeb** (DNS + syntax + disposable + role + MX-existence-only, no mailbox probe). This still replaces Abstract for disposable/role/MX checks and gives `valid=MX exists` verdicts. For catch-all/individual mailbox accuracy, users need port 25.
- Communicate honestly: free PaaS killed port 25 across the board (spam abuse). The honest answer: "fully free + full SMTP verification" combo no longer exists in 2026. Options: (a) free but reduced (Koyeb, no mailbox probe), (b) $2-3/mo for full capability (Hetzner CX11 ~€3.3/mo or Aeza/Nordhost cheaper).

## Note on Abstract free tier alternative
- User could also stack multiple free-tier API keys (Huntio, Verifalia free tier, Mailboxlayer) as an alternative to DIY, but user wants self-hosted.
