/*
 * FULL REPLACEMENT for Agent 2: "Verify Emails (AbstractAPI)" Code node.
 * Delete the entire node contents and paste this file.
 *
 * Keeps your exact logic: picks first deliverable, falls back to first
 * unknown, marks quota paths (now unreachable — server has no quota),
 * and writes final_email / email_valid_out / email_status_out.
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

const processItem = async (item) => {
  const d = { ...item.json };
  const cands = Array.isArray(d.email_candidates) ? d.email_candidates.map(c => ({ ...c })) : [];
  let pick = '', pickStatus = '', firstUnknown = '', quota = false;

  for (const c of cands) {
    const em = String(c.email || '').toLowerCase().trim();
    if (!em || !em.includes('@')) { c.verify_status = 'skipped'; continue; }
    const st = await verifyEmail(em);
    c.verify_status = st;
    if (st === 'quota_exhausted') { quota = true; break; }
    if (st === 'deliverable') { pick = em; pickStatus = 'verified_deliverable'; break; }
    if ((st === 'unknown' || st === 'error') && !firstUnknown) firstUnknown = em;
  }

  if (!pick && firstUnknown) { pick = firstUnknown; pickStatus = 'verified_unknown'; }

  if (quota) {
    d.email_status_out = 'unverified';
    if (pick) d.final_email = pick;
    d.email_valid_out = !!(d.final_email);
  } else if (pick) {
    d.final_email = pick; d.email_valid_out = true; d.email_status_out = pickStatus;
  } else if (cands.length) {
    d.final_email = ''; d.email_valid_out = false; d.email_status_out = 'no_valid_email';
  } else {
    d.email_valid_out = !!d.final_email; d.email_status_out = 'unverified';
  }

  d.email_candidates = cands;
  return { json: d };
};

const items = $input.all();
const CONCURRENCY = 5;
const out = new Array(items.length);
for (let i = 0; i < items.length; i += CONCURRENCY) {
  const chunk = items.slice(i, i + CONCURRENCY);
  const results = await Promise.all(chunk.map(processItem));
  results.forEach((r, idx) => { out[i + idx] = r; });
}
return out;
