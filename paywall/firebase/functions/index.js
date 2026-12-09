// Firebase Cloud Functions entry for the Where You Stand member check.
//
// Firebase Hosting serves the free site (dist/public minus the members-only files, see
// firebase.json "ignore"). Requests for /api/* and for members-only paths are rewritten
// to this function, which checks the __session cookie and serves the file from Cloud
// Storage. Member records live in Firestore (collection "ent").
import { onRequest } from 'firebase-functions/v2/https';
import { handle } from './core.js';

let admin = null;
async function services() {
  if (admin) return admin;
  const { initializeApp } = await import('firebase-admin/app');
  const { getFirestore } = await import('firebase-admin/firestore');
  const { getStorage } = await import('firebase-admin/storage');
  initializeApp();
  admin = { db: getFirestore(), bucket: getStorage().bucket(process.env.MEMBERS_BUCKET || undefined) };
  return admin;
}

// ENT: the small key/value store the core uses ("uid:<id>" and "cus:<stripe customer>").
export function firestoreEnt(db) {
  const doc = k => db.collection('ent').doc(encodeURIComponent(k));
  return {
    async get(k, type) { const s = await doc(k).get(); if (!s.exists) return null; const v = s.get('v'); return type === 'json' ? JSON.parse(v) : v; },
    async put(k, v) { await doc(k).set({ v: String(v), at: Date.now() }); },
    async delete(k) { await doc(k).delete(); }
  };
}

// ASSETS: members-only files from Cloud Storage, same paths as the site
// (gs://<bucket>/locked/s01.js for /locked/s01.js). Kept in memory for 5 minutes.
const TYPES = { js: 'text/javascript; charset=utf-8', json: 'application/json; charset=utf-8', html: 'text/html; charset=utf-8', css: 'text/css; charset=utf-8' };
export function storageAssets(bucket, ttlMs = 300e3) {
  const cache = new Map();
  return {
    async fetch(req) {
      const name = decodeURIComponent(new URL(req.url).pathname).replace(/^\/+/, '');
      if (!name || name.includes('..')) return new Response('Not found', { status: 404 });
      const hit = cache.get(name);
      if (hit && Date.now() - hit.at < ttlMs) return new Response(hit.body, { headers: { 'content-type': hit.type } });
      try {
        const [body] = await bucket.file(name).download();
        const type = TYPES[name.split('.').pop()] || 'application/octet-stream';
        cache.set(name, { body, type, at: Date.now() });
        return new Response(body, { headers: { 'content-type': type } });
      } catch (e) {
        if (e && e.code === 404) return new Response('Not found', { status: 404 });
        throw e;
      }
    }
  };
}

// Express-style request -> fetch Request, fetch Response -> Express-style response.
export function toRequest(req) {
  const host = req.get('x-forwarded-host') || req.get('host');
  const url = 'https://' + host + req.originalUrl;
  const headers = new Headers();
  for (const [k, v] of Object.entries(req.headers)) if (v != null) headers.set(k, Array.isArray(v) ? v.join(', ') : String(v));
  const hasBody = !['GET', 'HEAD'].includes(req.method);
  return new Request(url, { method: req.method, headers, body: hasBody ? (req.rawBody || null) : undefined });
}
export async function send(res, r) {
  res.status(r.status);
  r.headers.forEach((v, k) => res.set(k, v));
  res.send(Buffer.from(await r.arrayBuffer()));
}

export function envFrom(p, ENT, ASSETS) {
  return {
    PAYWALL: p.PAYWALL, FIREBASE_PROJECT_ID: p.FIREBASE_PROJECT_ID || p.GCLOUD_PROJECT,
    STRIPE_PRICE_MONTH: p.STRIPE_PRICE_MONTH, STRIPE_PRICE_YEAR: p.STRIPE_PRICE_YEAR, TRIAL_DAYS: p.TRIAL_DAYS,
    SESSION_SECRET: p.SESSION_SECRET, STRIPE_SECRET_KEY: p.STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET: p.STRIPE_WEBHOOK_SECRET,
    ENT, ASSETS
  };
}

let ASSETS_ONE = null;
export const gate = onRequest(
  { region: 'us-central1', secrets: ['SESSION_SECRET', 'STRIPE_SECRET_KEY', 'STRIPE_WEBHOOK_SECRET'], memory: '256MiB', maxInstances: 20 },
  async (req, res) => {
    const { db, bucket } = await services();
    ASSETS_ONE = ASSETS_ONE || storageAssets(bucket);
    await send(res, await handle(toRequest(req), envFrom(process.env, firestoreEnt(db), ASSETS_ONE)));
  }
);
