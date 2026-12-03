/* Offline verification for the Worker's Web Push crypto (api/src/index.js).
   Run: node test-push.mjs  — generates a fake browser subscription, encrypts
   a payload with the Worker's own code, decrypts it the way a browser's
   push service client would (RFC 8291), and checks the VAPID JWT signature.
   Proves the pipeline end-to-end without a live push service. */
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs';
// src/index.js is an ES module in a CommonJS-typed package (wrangler handles
// it); copy it to .mjs so plain node can import it for this test.
writeFileSync(new URL('./src-under-test.mjs', import.meta.url), readFileSync(new URL('./src/index.js', import.meta.url)));
const { _pushCrypto } = await import('./src-under-test.mjs');
unlinkSync(new URL('./src-under-test.mjs', import.meta.url));
import { webcrypto } from 'node:crypto';

const { vapidJwt, encryptPayload, b64uToBytes, bytesToB64u } = _pushCrypto;
const subtle = webcrypto.subtle;
const enc = new TextEncoder();
let failures = 0;
const ok = (name, cond) => { console.log((cond ? 'PASS' : 'FAIL') + '  ' + name); if (!cond) failures++; };

// --- a VAPID keypair, as gen-vapid.mjs would make ---
const vapid = await subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
const vapidPubRaw = new Uint8Array(await subtle.exportKey('raw', vapid.publicKey));
const vapidJwk = await subtle.exportKey('jwk', vapid.privateKey);
const env = { VAPID_PUBLIC: bytesToB64u(vapidPubRaw), VAPID_PRIVATE: vapidJwk.d };

// --- 1. VAPID JWT verifies against the public key ---
const jwt = await vapidJwt(env, 'https://fcm.googleapis.com');
const [h, p, s] = jwt.split('.');
const sigOk = await subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, vapid.publicKey,
  b64uToBytes(s), enc.encode(h + '.' + p));
ok('VAPID JWT signature verifies', sigOk);
const payload = JSON.parse(new TextDecoder().decode(b64uToBytes(p)));
ok('JWT aud/exp sane', payload.aud === 'https://fcm.googleapis.com' && payload.exp > Date.now() / 1000);

// --- 2. Payload encryption round-trips (RFC 8291 aes128gcm) ---
const ua = await subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
const uaPubRaw = new Uint8Array(await subtle.exportKey('raw', ua.publicKey));
const auth = webcrypto.getRandomValues(new Uint8Array(16));
const sub = { p256dh: bytesToB64u(uaPubRaw), auth: bytesToB64u(auth) };
const message = JSON.stringify({ title: 'Test', body: 'Naya exam aaya hai', url: '/exam-forms/x/' });
const body = await encryptPayload(sub, message);

// parse the aes128gcm header: salt(16) | rs(4) | idlen(1) | keyid
const salt = body.slice(0, 16);
const idlen = body[20];
const senderPub = body.slice(21, 21 + idlen);
const cipher = body.slice(21 + idlen);
ok('header carries the ephemeral public key', idlen === 65 && senderPub[0] === 4);

const senderKey = await subtle.importKey('raw', senderPub, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
const shared = new Uint8Array(await subtle.deriveBits({ name: 'ECDH', public: senderKey }, ua.privateKey, 256));
const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let k = 0; for (const x of a) { o.set(x, k); k += x.length; } return o; };
const hkdf = async (raw, saltB, info, bits) => new Uint8Array(await subtle.deriveBits(
  { name: 'HKDF', hash: 'SHA-256', salt: saltB, info }, await subtle.importKey('raw', raw, 'HKDF', false, ['deriveBits']), bits));
const ikm = await hkdf(shared, auth, cat(enc.encode('WebPush: info\0'), uaPubRaw, senderPub), 256);
const cek = await hkdf(ikm, salt, enc.encode('Content-Encoding: aes128gcm\0'), 128);
const nonce = await hkdf(ikm, salt, enc.encode('Content-Encoding: nonce\0'), 96);
const aesKey = await subtle.importKey('raw', cek, 'AES-GCM', false, ['decrypt']);
const plain = new Uint8Array(await subtle.decrypt({ name: 'AES-GCM', iv: nonce, tagLength: 128 }, aesKey, cipher));
ok('decrypted record ends with the 0x02 padding delimiter', plain[plain.length - 1] === 2);
ok('payload round-trips exactly', new TextDecoder().decode(plain.slice(0, -1)) === message);

console.log(failures ? '\n' + failures + ' FAILURES' : '\nALL PUSH CRYPTO CHECKS PASSED');
process.exit(failures ? 1 : 0);
