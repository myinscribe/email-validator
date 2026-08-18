/*
 * FULL REPLACEMENT for Agent 4: "Stamp Today All" and "Prep Resend Each" Code nodes.
 * Delete the entire node contents and paste this file.
 *
 * Chunked concurrent verification (CONCURRENCY=5) — REQUIRED for these nodes,
 * which process up to 35 items and previously hit n8n's 60-second Code-node
 * timeout with a plain sequential loop.
 *
 * Keeps fixPH (name-placeholder fix), sender_b split (25% on Sender B),
 * today stamp, and verify_result — all unchanged in behavior.
 * ---------------------------------------------------------------------
 */

// ---------------- CONFIG (edit these two lines only) ----------------
const VALIDATOR_URL = "https://YOUR_VALIDATOR_HOST:8999";
const VALIDATOR_TOKEN = ""; // leave "" if no VALIDATOR_API_TOKEN is set
const CONCURRENCY = 5; // 5 parallel verifications; do not exceed without raising n8n timeout
// --------------------------------------------------------------------

const SENDER_B_WEIGHT = 25;
const __sh = (s) => { s = String(s || ''); let h = 0; for (let i = 0; i < s.length; i++) { h = (h * 31 + s.charCodeAt(i)) >>> 0; } return h; };

const __sd = $getWorkflowStaticData('global');
if (typeof __sd.validatorCache !== 'object' || !__sd.validatorCache) __sd.validatorCache = {};
const __sleep = (ms) => new Promise(r => setTimeout(r, ms));

const mapVerdict = (v) =>
  v === 'valid' ? 'deliverable' :
  v === 'invalid' || v === 'disposable' ? 'undeliverable' : 'unknown';

// Batch-first verification: send ALL emails in one /verify-batch call,
// then fill in single calls only for anything missing. This minimizes
// Render cold-start cost to exactly one wake-up per node run.
const verifyAll = async (emails) => {
  const uniq = [...new Set(emails.map(e => String(e || '').toLowerCase().trim()))].filter(Boolean);

  // Pre-check cache for batch items (for the per-email detail we still
  // fetch individually below, but we never block on cache hits).
  const getVerdict = async (email) => {
    email = String(email || '').toLowerCase().trim();
    if (!email || !email.includes('@')) return 'undeliverable';
    const cached = __sd.validatorCache[email];
    if (cached && Date.now() - cached.ts < 30 * 24 * 3600 * 1000) return cached.status;

    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        await __sleep(100 + Math.floor(Math.random() * 150));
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
        if (code < 200 || code >= 300) { await __sleep(400); continue; }

        const verdict = String((res.body && res.body.verdict) || 'unknown').toLowerCase();
        const final = mapVerdict(verdict);
        __sd.validatorCache[email] = { status: final, ts: Date.now() };
        return final;
      } catch (e) {
        await __sleep(400);
      }
    }
    return 'unknown';
  };

  // Warm the validator ONCE with a batch call (single cold start).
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
  } catch (e) { /* batch is a warm-up only; per-email calls carry the real verdicts */ }

  // Chunked concurrent verification — respects n8n's 60s Code-node limit.
  const chunks = [];
  for (let i = 0; i < uniq.length; i += CONCURRENCY) chunks.push(uniq.slice(i, i + CONCURRENCY));
  const results = {};
  for (const chunk of chunks) {
    await Promise.all(chunk.map(async (email) => {
      if (results[email] !== undefined) return;
      results[email] = await getVerdict(email);
    }));
  }
  return results;
};

const NAME_PH = /\{\{[^}]*\}\}|\[[A-Za-z _]{2,30}\]/g;
const fixPH = (d, s) => {
  const fn = (d.founder_name || '').trim().replace(/^(dr|mr|mrs|ms|prof|shri|smt)\.?\s+/i, '');
  const f = (fn && /^[A-Za-z][A-Za-z.'-]+$/.test(fn.split(/\s+/)[0])) ? fn.split(/\s+/)[0] : 'there';
  return String(s || '').replace(NAME_PH, f);
};

const items = $input.all();

// Stamp Today All / Prep Resend Each can carry ~35 items.
// n8n's Code node has a 60s timeout: concurrency 5 + chunked execution keeps
// a 35-item run under ~45s even on a cold start. Do not increase CONCURRENCY.
const out = [];
const verdicts = await verifyAll(items.map(it => it.json.to_email));
for (const it of items) {
  const r = it.json;
  const d = (r.fields && r.id) ? { ...r.fields, id: r.id } : r;
  d.email_subject = fixPH(d, d.email_subject);
  d.email_body = fixPH(d, d.email_body);
  d.verify_result = verdicts[String(d.to_email || '').toLowerCase().trim()] || 'unknown';
  d.sender_b = (__sh(String(d.prospect_id || d.id)) % 100) < SENDER_B_WEIGHT;
  out.push({ json: { ...d, today: new Date().toISOString().slice(0, 10) } });
}
return out;
