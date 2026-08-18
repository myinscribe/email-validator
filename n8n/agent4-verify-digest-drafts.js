/*
 * FULL REPLACEMENT for Agent 4: "Verify Digest Drafts" Code node.
 * Delete the entire node contents and paste this file.
 *
 * Capped at 25 items per run (slice(0, 25)) — this node REQUIRED this exact
 * cap during the Abstract era to survive n8n's 60-second Code-node timeout.
 * Sequential verification (CONCURRENCY=1) — digest verification must stay
 * gentle on rate limits; the batch warm-up still keeps cold starts to one.
 *
 * Keeps the digest-draft verify_result behavior unchanged.
 * ---------------------------------------------------------------------
 */

// ---------------- CONFIG (edit these two lines only) ----------------
const VALIDATOR_URL = "https://YOUR_VALIDATOR_HOST:8999";
const VALIDATOR_TOKEN = ""; // leave "" if no VALIDATOR_API_TOKEN is set
const MAX_ITEMS = 25;      // do not raise — this is the Abstract-era limit that keeps the node under n8n's 60s timeout
// --------------------------------------------------------------------

const __sd = $getWorkflowStaticData('global');
if (typeof __sd.validatorCache !== 'object' || !__sd.validatorCache) __sd.validatorCache = {};
const __sleep = (ms) => new Promise(r => setTimeout(r, ms));

const mapVerdict = (v) =>
  v === 'valid' ? 'deliverable' :
  v === 'invalid' || v === 'disposable' ? 'undeliverable' : 'unknown';

const verifyEmail = async (email) => {
  email = String(email || '').toLowerCase().trim();
  if (!email || !email.includes('@')) return 'undeliverable';

  const cached = __sd.validatorCache[email];
  if (cached && Date.now() - cached.ts < 30 * 24 * 3600 * 1000) return cached.status;

  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      await __sleep(150 + Math.floor(Math.random() * 250));
      const headers = { 'Accept': 'application/json' };
      if (VALIDATOR_TOKEN) headers['Authorization'] = 'Bearer ' + VALIDATOR_TOKEN;

      const res = await this.helpers.httpRequest({
        method: 'GET',
        url: VALIDATOR_URL + '/verify?email=' + encodeURIComponent(email),
        json: true,
        returnFullResponse: true,
        ignoreHttpStatusErrors: true,
        timeout: 12000,
        headers,
      });

      const code = Number(res.statusCode || 0);
      if (code < 200 || code >= 300) { await __sleep(500); continue; }

      const verdict = String((res.body && res.body.verdict) || 'unknown').toLowerCase();
      const final = mapVerdict(verdict);
      __sd.validatorCache[email] = { status: final, ts: Date.now() };
      return final;
    } catch (e) {
      await __sleep(500);
    }
  }
  return 'unknown';
};

// --- Batch warm-up: single cold start, then sequential per-email lookups ---
const items = $input.all().slice(0, MAX_ITEMS);
const uniq = [...new Set(items.map(it => String(it.json.to_email || it.json.email || '')).map(e => e.toLowerCase().trim()))].filter(Boolean);
try {
  const headers = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
  if (VALIDATOR_TOKEN) headers['Authorization'] = 'Bearer ' + VALIDATOR_TOKEN;
  await this.helpers.httpRequest({
    method: 'POST',
    url: VALIDATOR_URL + '/verify-batch',
    json: { emails: uniq.slice(0, 40) },
    headers,
    timeout: 25000,
    ignoreHttpStatusErrors: true,
    returnFullResponse: true,
  });
} catch (e) { /* warm-up only; per-email calls carry the real verdicts */ }

const out = [];
for (const it of items) {
  const r = it.json;
  const d = (r.fields && r.id) ? { ...r.fields, id: r.id } : r;
  d.verify_result = await verifyEmail(d.to_email || d.email);
  out.push({ json: d });
}
return out;
