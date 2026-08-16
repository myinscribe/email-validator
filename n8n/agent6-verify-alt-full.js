/*
 * FULL REPLACEMENT for Agent 6: "Verify Alt Email (AbstractAPI)" Code node.
 * Delete the entire node contents and paste this file.
 *
 * Keeps your logic: verifies primary_alt_email then alt_contact_email,
 * picks first deliverable, falls back to first unknown.
 * ---------------------------------------------------------------------
 */

// ---------------- CONFIG (edit these two lines only) ----------------
const VALIDATOR_URL = "https://YOUR_VALIDATOR_HOST:8999";
const VALIDATOR_TOKEN = ""; // leave "" if no VALIDATOR_API_TOKEN is set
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

const out = [];
for (const item of $input.all()) {
  const d = { ...item.json };
  let best = '', status = 'no_valid_alt';
  for (const cand of [d.primary_alt_email, d.alt_contact_email]) {
    const em = String(cand || '').toLowerCase().trim();
    if (!em || !em.includes('@')) continue;
    const st = await verifyEmail(em);
    if (st === 'quota_exhausted') { best = em; status = 'alt_unverified'; break; }
    if (st === 'deliverable') { best = em; status = 'alt_verified'; break; }
    if ((st === 'unknown' || st === 'error') && !best) { best = em; status = 'alt_unknown'; }
  }
  d.best_email = best;
  d.alt_verify_status = status;
  out.push({ json: d });
}
return out;
