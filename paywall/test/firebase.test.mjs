// Checks the Firebase adapter (functions/index.js) with fake Firestore and Storage.
import assert from 'node:assert/strict';
import { firestoreEnt, storageAssets, toRequest, send, envFrom } from '../firebase/functions/index.js';
import { handle } from '../firebase/functions/core.js';

const docs = new Map();
const db = { collection: c => ({ doc: id => ({
  get: async () => ({ exists: docs.has(c + '/' + id), get: f => docs.get(c + '/' + id)[f] }),
  set: async v => { docs.set(c + '/' + id, v); }, delete: async () => { docs.delete(c + '/' + id); } }) }) };
const ent = firestoreEnt(db);
await ent.put('uid:a/b', JSON.stringify({ comp: true }));
assert.deepEqual(await ent.get('uid:a/b', 'json'), { comp: true });
await ent.delete('uid:a/b'); assert.equal(await ent.get('uid:a/b'), null);

const files = { 'locked/s01.js': 'x=1', 'data/sdoh.json': '{}' };
let downloads = 0;
const bucket = { file: n => ({ download: async () => { downloads++; if (!(n in files)) { const e = new Error('nf'); e.code = 404; throw e; } return [Buffer.from(files[n])]; } }) };
const assets = storageAssets(bucket);
const r1 = await assets.fetch(new Request('https://x/locked/s01.js'));
assert.equal(await r1.text(), 'x=1'); assert.match(r1.headers.get('content-type'), /javascript/);
await assets.fetch(new Request('https://x/locked/s01.js')); assert.equal(downloads, 1, 'cached');
assert.equal((await assets.fetch(new Request('https://x/locked/nope.js'))).status, 404);
assert.equal((await assets.fetch(new Request('https://x/locked/..%2Fsecret'))).status, 404);

// Express-like request through the core, paywall on, no cookie -> 402; sdoh free -> 200.
function fakeReq(path, method = 'GET', headers = {}) {
  return { method, originalUrl: path, headers: { host: 'whereyoustand.app', ...headers }, get(h) { return this.headers[h.toLowerCase()]; } };
}
function fakeRes() { return { code: 0, hdr: {}, body: null, status(c) { this.code = c; }, set(k, v) { this.hdr[k] = v; }, send(b) { this.body = b; } }; }
const env = envFrom({ PAYWALL: 'on', GCLOUD_PROJECT: 'proj', SESSION_SECRET: 's' }, ent, assets);
assert.equal(env.FIREBASE_PROJECT_ID, 'proj');
let res = fakeRes(); await send(res, await handle(toRequest(fakeReq('/locked/s01.js')), env)); assert.equal(res.code, 402);
res = fakeRes(); await send(res, await handle(toRequest(fakeReq('/data/sdoh.json')), env)); assert.equal(res.code, 200); assert.equal(res.body.toString(), '{}');
res = fakeRes(); await send(res, await handle(toRequest(fakeReq('/api/session', 'POST', { 'content-type': 'application/json' })), env));
assert.equal(res.code, 200); assert.match(res.hdr['set-cookie'] || '', /^__session=;/);
console.log('All Firebase adapter checks passed');
