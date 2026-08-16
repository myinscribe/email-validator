/*
 * ---------------------------------------------------------------------------
 * DROP-IN REPLACEMENT for Abstract API in n8n Code nodes.
 *
 * Replaces the verifyEmail() helper used in your Agent 2, 4 and 6 workflows.
 *
 * WHAT CHANGED:
 *   - Calls your own validator server instead of abstractapi.com
 *   - Same contract: returns 'deliverable' | 'undeliverable' | 'unknown' |
 *     'error' (no more 'quota_exhausted' from here — the server has no quota)
 *   - Keeps your 30-day staticData cache exactly as before
 *
 * SETUP (one time):
 *   1. Run the validator server somewhere (cheap VPS / Fly.io / Railway;
 *      later beside your self-hosted n8n).
 *      See GUIDE.md in the email-validator project.
 *   2. Set VALIDATOR_URL below to https://your-server:8999
 *      (or https://<app>.fly.dev etc.)
 *   3. If you set VALIDATOR_API_TOKEN, add it as Bearer below.
 *
 * CONTRACT MAP (validator verdict -> Abstract status):
 *   valid        -> deliverable
 *   invalid      -> undeliverable
 *   disposable   -> undeliverable
 *   risky        -> unknown        (catch-all: unconfirmed, like Abstract)
 *   unknown      -> unknown
 * ---------------------------------------------------------------------------
 */

// ============================================================
// CONFIG — edit these two lines only
// ============================================================
const VALIDATOR_URL = "https://YOUR_VALIDATOR_HOST:8999";
const VALIDATOR_TOKEN = ""; // leave "" if you didn't set VALIDATOR_API_TOKEN

// ============================================================
// HELPER — paste everything below this line into each node
// ============================================================
const __sd = $getWorkflowStaticData('global');
if (typeof __sd.validatorCache !== 'object' || !__sd.validatorCache) __sd.validatorCache = {};

const __sleep = (ms) => new Promise(r => setTimeout(r, ms));

// Map our validator verdict to the Abstract status your IF nodes expect
const mapVerdict = (v) =>
  v === 'valid' ? 'deliverable' :
  v === 'invalid' || v === 'disposable' ? 'undeliverable' :
  'unknown';

const verifyEmail = async (email) => {
  email = String(email || '').toLowerCase().trim();
  if (!email || !email.includes('@')) return 'undeliverable';

  // 30-day cache, same semantics as your Abstract cache
  const cached = __sd.validatorCache[email];
  if (cached && Date.now() - cached.ts < 30 * 24 * 3600 * 1000) return cached.status;

  let lastErr = '';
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
      if (code < 200 || code >= 300) {
        lastErr = 'http ' + code;
        continue;
      }

      const verdict = String((res.body && res.body.verdict) || 'unknown').toLowerCase();
      const final = mapVerdict(verdict);
      __sd.validatorCache[email] = { status: final, ts: Date.now() };
      return final;
    } catch (e) {
      lastErr = String(e);
      await __sleep(500);
    }
  }
  // Network failure: treat as unknown (never hard-reject a good address).
  // NOTE: if your server is down, everything reads 'unknown'. Fix the server.
  return 'unknown';
};
