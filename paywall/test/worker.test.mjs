// Checks the paywall worker without any real accounts: run with
//   node paywall/test/worker.test.mjs
import assert from 'node:assert/strict';
import worker from '../worker.js';

const enc = s => new TextEncoder().encode(s);
const b64u = b => Buffer.from(b).toString('base64url');

// Fake Firebase signing key, served in place of Google's public keys.
const kp = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
const pub = { ...(await crypto.subtle.exportKey('jwk', kp.publicKey)), kid: 'k1', alg: 'RS256', use: 'sig' };
async function idToken(sub, over = {}) {
  const now = Math.floor(Date.now() / 1000);
  const head = b64u(enc(JSON.stringify({ alg: 'RS256', kid: 'k1' })));
  const body = b64u(enc(JSON.stringify({ aud: 'proj', iss: 'https://securetoken.google.com/proj', sub, email: sub + '@x.test', iat: now, exp: now + 3600, ...over })));
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', kp.privateKey, enc(head + '.' + body));
  return head + '.' + body + '.' + b64u(new Uint8Array(sig));
}

const stripeCalls = [];
globalThis.fetch = async (url, opt = {}) => {
  url = String(url);
  if (url.includes('googleapis.com')) return new Response(JSON.stringify({ keys: [pub] }));
  if (url.startsWith('https://api.stripe.com/v1/')) {
    stripeCalls.push({ url, opt });
    if (url.endsWith('/checkout/sessions')) return new Response(JSON.stringify({ url: 'https://checkout.stripe.com/c/test' }));
    if (url.includes('/subscriptions/sub_1')) return new Response(JSON.stringify({ id: 'sub_1', customer: 'cus_1', status: 'active', items: { data: [{ current_period_end: Math.floor(Date.now() / 1000) + 86400 * 30, price: { recurring: { interval: 'year' } } }] } }));
  }
  return new Response('?', { status: 404 });
};

const kv = new Map();
const env = {
  PAYWALL: 'on', FIREBASE_PROJECT_ID: 'proj', SESSION_SECRET: 'test-secret-123', STRIPE_SECRET_KEY: 'sk_test', STRIPE_WEBHOOK_SECRET: 'whsec_test',
  STRIPE_PRICE_MONTH: 'price_m', STRIPE_PRICE_YEAR: 'price_y', TRIAL_DAYS: '0',
  ENT: { get: async (k, t) => kv.has(k) ? (t === 'json' ? JSON.parse(kv.get(k)) : kv.get(k)) : null, put: async (k, v) => kv.set(k, v), delete: async k => kv.delete(k) },
  ASSETS: { fetch: async req => new Response('asset:' + new URL(req.url).pathname) }
};
const call = (path, opt = {}, e = env) => worker.fetch(new Request('https://whereyoustand.app' + path, opt), e, {});
const cookieOf = r => (r.headers.get('set-cookie') || '').split(';')[0];

// 1. Public things are open.
assert.equal(await (await call('/')).text(), 'asset:/');
assert.equal(await (await call('/quiz.json')).text(), 'asset:/quiz.json');
// 2. Locked things are closed to strangers.
for (const p of ['/locked/s01.js', '/data/congress.json', '/judges.json', '/news/CA.json']) assert.equal((await call(p)).status, 402, p);
// 3. Switch off: everything open.
assert.equal((await call('/locked/s01.js', {}, { ...env, PAYWALL: 'off' })).status, 200);
// The Help page and its Census numbers stay free with the paywall on.
for (const p of ['/help.html', '/help/base.js', '/data/sdoh.json', '/grades.html', '/grades/data.js', '/grades/grades.js']) assert.equal((await call(p)).status, 200, p);
assert.equal((await call('/data/sdoh.json.bak')).status, 402);
// 4. A bad or missing token gets no session.
let r = await call('/api/session', { method: 'POST' });
assert.equal((await r.json()).signedIn, false);
r = await call('/api/session', { method: 'POST', headers: { authorization: 'Bearer ' + await idToken('u1', { aud: 'other' }) } });
assert.equal((await r.json()).signedIn, false);
// 5. Signed in, not paid: cookie says unpaid, locked stays closed.
const tok = await idToken('u1');
r = await call('/api/session', { method: 'POST', headers: { authorization: 'Bearer ' + tok } });
let s = await r.json(); assert.equal(s.signedIn, true); assert.equal(s.paid, false);
assert.equal((await call('/locked/s01.js', { headers: { cookie: cookieOf(r) } })).status, 402);
// 6. Checkout makes a Stripe session tied to the member.
r = await call('/api/checkout', { method: 'POST', headers: { authorization: 'Bearer ' + tok }, body: JSON.stringify({ plan: 'year' }) });
assert.equal((await r.json()).url, 'https://checkout.stripe.com/c/test');
const body = new URLSearchParams(stripeCalls.at(-1).opt.body);
assert.equal(body.get('line_items[0][price]'), 'price_y'); assert.equal(body.get('client_reference_id'), 'u1');
// 7. Webhook with a wrong signature is refused; a right one unlocks.
const ev = JSON.stringify({ type: 'checkout.session.completed', data: { object: { mode: 'subscription', client_reference_id: 'u1', subscription: 'sub_1' } } });
assert.equal((await call('/api/stripe-webhook', { method: 'POST', body: ev, headers: { 'stripe-signature': 't=1,v1=00' } })).status, 400);
const t = Math.floor(Date.now() / 1000);
const key = await crypto.subtle.importKey('raw', enc('whsec_test'), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
const v1 = Buffer.from(await crypto.subtle.sign('HMAC', key, enc(t + '.' + ev))).toString('hex');
assert.equal((await call('/api/stripe-webhook', { method: 'POST', body: ev, headers: { 'stripe-signature': `t=${t},v1=${v1}` } })).status, 200);
r = await call('/api/session', { method: 'POST', headers: { authorization: 'Bearer ' + tok } });
s = await r.json(); assert.equal(s.paid, true); assert.equal(s.plan, 'year');
const c = cookieOf(r);
assert.equal(await (await call('/locked/s01.js', { headers: { cookie: c } })).text(), 'asset:/locked/s01.js');
// 8. A forged cookie is refused.
const forged = c.replace(/=([^.]+)\./, (m, d) => '=' + b64u(enc(JSON.stringify({ uid: 'u2', paid: true, exp: t + 999 }))) + '.');
assert.equal((await call('/locked/s01.js', { headers: { cookie: forged } })).status, 402);
// 9. Cancelled subscription locks again.
const ev2 = JSON.stringify({ type: 'customer.subscription.deleted', data: { object: { id: 'sub_1', customer: 'cus_1', status: 'canceled', items: { data: [] } } } });
const v2 = Buffer.from(await crypto.subtle.sign('HMAC', key, enc(t + '.' + ev2))).toString('hex');
await call('/api/stripe-webhook', { method: 'POST', body: ev2, headers: { 'stripe-signature': `t=${t},v1=${v2}` } });
s = await (await call('/api/session', { method: 'POST', headers: { authorization: 'Bearer ' + tok } })).json();
assert.equal(s.paid, false);
// 10. Account deletion removes the record.
assert.equal((await call('/api/delete-account', { method: 'POST', headers: { authorization: 'Bearer ' + tok } })).status, 200);
assert.equal(kv.has('uid:u1'), false);
console.log('All 11 paywall checks passed');
