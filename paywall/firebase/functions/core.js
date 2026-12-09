// Where You Stand member check (host-neutral; runs on Firebase Cloud Functions).
//
// Serves the built site from dist/public. Everything except the shell, the free
// quiz, the About page and icons is "locked": it is only served to a browser that
// carries a valid session cookie for a member with an active subscription.
//
// Switch: env.PAYWALL = "on" locks; anything else serves everything to everyone.
//
// Sign-in: Firebase Authentication (Apple, Google, email link). The page sends the
// Firebase ID token to /api/session; this worker checks it against Google's public
// keys and sets a signed, HttpOnly cookie that lasts one hour.
// Payments: Stripe Checkout (web). Stripe's webhook marks the member active in ENT.

const LOCKED = [/^\/locked\//, /^\/data\//, /^\/news\//, /^\/newsleg\//, /^\/hr\//,
  /^\/judges\.json$/, /^\/lobby\.json$/];
// Free with no account: the Census numbers behind the Help page (no grades or votes).
const FREE = [/^\/data\/sdoh\.json$/];
// Firebase Hosting passes only a cookie named __session through to functions.
const COOKIE = '__session';
const SESSION_SECONDS = 3600;
const JWKS_URL = 'https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com';

// Host-neutral: takes a fetch Request and an env with ENT (get/put/delete) and
// ASSETS (fetch), returns a Response. Used by Firebase (functions/index.js) and,
// if ever wanted, Cloudflare (../../worker.js).
export async function handle(req, env) {
    const url = new URL(req.url);
    const p = url.pathname;
    try {
      if (p === '/api/session' && req.method === 'POST') return session(req, env);
      if (p === '/api/logout' && req.method === 'POST') return json({ ok: true }, 200, clearCookie());
      if (p === '/api/checkout' && req.method === 'POST') return checkout(req, env, url);
      if (p === '/api/portal' && req.method === 'POST') return portal(req, env, url);
      if (p === '/api/delete-account' && req.method === 'POST') return deleteAccount(req, env);
      if (p === '/api/stripe-webhook' && req.method === 'POST') return stripeWebhook(req, env);
      if (p.startsWith('/api/')) return json({ error: 'not found' }, 404);
      if (!FREE.some(r => r.test(p)) && LOCKED.some(r => r.test(p)) && paywallOn(env)) {
        const s = await readCookie(req, env);
        if (!s || !s.paid) return new Response('Members only', { status: 402, headers: { 'cache-control': 'no-store' } });
        const res = await env.ASSETS.fetch(req);
        const out = new Response(res.body, res);
        out.headers.set('cache-control', 'private, no-store');
        return out;
      }
      return env.ASSETS.fetch(req);
    } catch (e) {
      return json({ error: 'server error' }, 500);
    }
}

const paywallOn = env => String(env.PAYWALL || '').toLowerCase() === 'on';

// ---------- session ----------
async function session(req, env) {
  if (!paywallOn(env)) return json({ paywall: false, paid: true });
  const user = await userFrom(req, env);
  if (!user) return json({ paywall: true, signedIn: false, paid: false }, 200, clearCookie());
  const ent = await getEnt(env, user.uid);
  const paid = isActive(ent);
  const exp = Math.floor(Date.now() / 1000) + SESSION_SECONDS;
  const cookie = await sign(env, { uid: user.uid, paid, exp });
  return json({ paywall: true, signedIn: true, paid, plan: ent && ent.plan || null, renews: ent && ent.end || null },
    200, { 'set-cookie': `${COOKIE}=${cookie}; Path=/; Max-Age=${SESSION_SECONDS}; HttpOnly; Secure; SameSite=Lax` });
}

function isActive(ent) {
  if (!ent) return false;
  if (ent.comp) return true; // complimentary access (press, testers, Partners' members)
  const ok = ent.status === 'active' || ent.status === 'trialing' || ent.status === 'past_due';
  return ok && (!ent.end || ent.end * 1000 > Date.now() - 3 * 86400e3);
}

async function getEnt(env, uid) { return env.ENT ? await env.ENT.get('uid:' + uid, 'json') : null; }
async function putEnt(env, uid, v) { await env.ENT.put('uid:' + uid, JSON.stringify(v)); }

// ---------- Firebase ID token check ----------
async function userFrom(req, env) {
  const h = req.headers.get('authorization') || '';
  const tok = h.startsWith('Bearer ') ? h.slice(7) : null;
  if (!tok) return null;
  return verifyFirebase(tok, env);
}

let JWKS = null, JWKS_AT = 0;
async function keys() {
  if (JWKS && Date.now() - JWKS_AT < 3600e3) return JWKS;
  const r = await fetch(JWKS_URL, { cf: { cacheTtl: 3600 } });
  JWKS = (await r.json()).keys; JWKS_AT = Date.now();
  return JWKS;
}

async function verifyFirebase(tok, env) {
  const parts = tok.split('.');
  if (parts.length !== 3) return null;
  const head = JSON.parse(b64urlText(parts[0]));
  const body = JSON.parse(b64urlText(parts[1]));
  if (head.alg !== 'RS256') return null;
  const proj = env.FIREBASE_PROJECT_ID;
  const now = Math.floor(Date.now() / 1000);
  if (body.aud !== proj || body.iss !== 'https://securetoken.google.com/' + proj) return null;
  if (!body.sub || body.exp < now - 60 || body.iat > now + 60) return null;
  const jwk = (await keys()).find(k => k.kid === head.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64urlBytes(parts[2]),
    new TextEncoder().encode(parts[0] + '.' + parts[1]));
  return ok ? { uid: body.sub, email: body.email || null } : null;
}

// ---------- signed cookie ----------
async function hmacKey(secret) {
  return crypto.subtle.importKey('raw', new TextEncoder().encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
}
async function sign(env, obj) {
  const data = b64url(new TextEncoder().encode(JSON.stringify(obj)));
  const sig = await crypto.subtle.sign('HMAC', await hmacKey(env.SESSION_SECRET), new TextEncoder().encode(data));
  return data + '.' + b64url(new Uint8Array(sig));
}
async function readCookie(req, env) {
  const c = (req.headers.get('cookie') || '').split(/;\s*/).find(x => x.startsWith(COOKIE + '='));
  if (!c) return null;
  const [data, sig] = c.slice(COOKIE.length + 1).split('.');
  if (!data || !sig) return null;
  const ok = await crypto.subtle.verify('HMAC', await hmacKey(env.SESSION_SECRET), b64urlBytes(sig), new TextEncoder().encode(data));
  if (!ok) return null;
  const s = JSON.parse(b64urlText(data));
  return s.exp > Date.now() / 1000 ? s : null;
}
const clearCookie = () => ({ 'set-cookie': `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax` });

// ---------- Stripe ----------
async function stripe(env, path, params, method = 'POST') {
  const r = await fetch('https://api.stripe.com/v1/' + path, {
    method,
    headers: { authorization: 'Bearer ' + env.STRIPE_SECRET_KEY, 'content-type': 'application/x-www-form-urlencoded' },
    body: params ? new URLSearchParams(params).toString() : undefined
  });
  const j = await r.json();
  if (!r.ok) throw new Error((j.error && j.error.message) || 'stripe error');
  return j;
}

async function checkout(req, env, url) {
  const user = await userFrom(req, env);
  if (!user) return json({ error: 'sign in first' }, 401);
  const body = await req.json().catch(() => ({}));
  const price = body.plan === 'year' ? env.STRIPE_PRICE_YEAR : env.STRIPE_PRICE_MONTH;
  const ent = await getEnt(env, user.uid);
  const params = {
    mode: 'subscription',
    'line_items[0][price]': price,
    'line_items[0][quantity]': '1',
    client_reference_id: user.uid,
    'subscription_data[metadata][uid]': user.uid,
    success_url: url.origin + '/?welcome=1',
    cancel_url: url.origin + '/?checkout=cancel',
    allow_promotion_codes: 'true'
  };
  if (env.TRIAL_DAYS && Number(env.TRIAL_DAYS) > 0) params['subscription_data[trial_period_days]'] = String(env.TRIAL_DAYS);
  if (ent && ent.customer) params.customer = ent.customer;
  else if (user.email) params.customer_email = user.email;
  const s = await stripe(env, 'checkout/sessions', params);
  return json({ url: s.url });
}

async function portal(req, env, url) {
  const user = await userFrom(req, env);
  if (!user) return json({ error: 'sign in first' }, 401);
  const ent = await getEnt(env, user.uid);
  if (!ent || !ent.customer) return json({ error: 'no subscription' }, 404);
  const s = await stripe(env, 'billing_portal/sessions', { customer: ent.customer, return_url: url.origin + '/' });
  return json({ url: s.url });
}

// Apple guideline 5.1.1(v): accounts made in the app must be deletable in the app.
// The page deletes the Firebase user itself; this ends the subscription and the record.
async function deleteAccount(req, env) {
  const user = await userFrom(req, env);
  if (!user) return json({ error: 'sign in first' }, 401);
  const ent = await getEnt(env, user.uid);
  if (ent && ent.sub && ent.status !== 'canceled') {
    try { await stripe(env, 'subscriptions/' + ent.sub, null, 'DELETE'); } catch (e) {}
  }
  if (ent && ent.customer) await env.ENT.delete('cus:' + ent.customer);
  await env.ENT.delete('uid:' + user.uid);
  return json({ ok: true }, 200, clearCookie());
}

async function stripeWebhook(req, env) {
  const raw = await req.text();
  if (!(await stripeSigOk(raw, req.headers.get('stripe-signature') || '', env.STRIPE_WEBHOOK_SECRET)))
    return json({ error: 'bad signature' }, 400);
  const ev = JSON.parse(raw);
  const o = ev.data && ev.data.object || {};
  if (ev.type === 'checkout.session.completed' && o.mode === 'subscription') {
    const uid = o.client_reference_id;
    if (uid) {
      const sub = await stripe(env, 'subscriptions/' + o.subscription, null, 'GET');
      await saveSub(env, uid, sub);
    }
  } else if (ev.type && ev.type.startsWith('customer.subscription.')) {
    const uid = (o.metadata && o.metadata.uid) || await env.ENT.get('cus:' + o.customer);
    if (uid) await saveSub(env, uid, o);
  }
  return json({ received: true });
}

async function saveSub(env, uid, sub) {
  const item = sub.items && sub.items.data && sub.items.data[0];
  const end = sub.current_period_end || (item && item.current_period_end) || null;
  const interval = item && item.price && item.price.recurring && item.price.recurring.interval;
  const old = await getEnt(env, uid) || {};
  await putEnt(env, uid, { ...old, source: 'stripe', customer: sub.customer, sub: sub.id, status: sub.status,
    plan: interval === 'year' ? 'year' : 'month', end, updated: Math.floor(Date.now() / 1000) });
  await env.ENT.put('cus:' + sub.customer, uid);
}

async function stripeSigOk(raw, header, secret) {
  if (!secret) return false;
  const parts = Object.fromEntries(header.split(',').map(kv => kv.split('=')).filter(a => a.length === 2 && a[0] !== 'v1'));
  const sigs = header.split(',').filter(kv => kv.startsWith('v1=')).map(kv => kv.slice(3));
  const t = parts.t;
  if (!t || !sigs.length || Math.abs(Date.now() / 1000 - Number(t)) > 300) return false;
  const mac = await crypto.subtle.sign('HMAC', await hmacKey(secret), new TextEncoder().encode(t + '.' + raw));
  const hex = [...new Uint8Array(mac)].map(b => b.toString(16).padStart(2, '0')).join('');
  return sigs.some(s => timingSafeEq(s, hex));
}
function timingSafeEq(a, b) { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; }

// ---------- helpers ----------
function json(obj, status = 200, headers = {}) {
  return new Response(JSON.stringify(obj), { status, headers: { 'content-type': 'application/json', 'cache-control': 'no-store', ...headers } });
}
function b64url(bytes) { let s = ''; bytes.forEach(b => s += String.fromCharCode(b)); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
function b64urlBytes(s) { s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; const bin = atob(s); return Uint8Array.from(bin, c => c.charCodeAt(0)); }
function b64urlText(s) { return new TextDecoder().decode(b64urlBytes(s)); }

export const _test = { verifyFirebase, stripeSigOk, sign, readCookie, isActive, LOCKED, FREE };
