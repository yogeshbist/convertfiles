/* One-time VAPID key generation for Web Push. Run: node gen-vapid.mjs
   Prints the PUBLIC key (safe: it goes into js/push.js and wrangler.toml)
   and the PRIVATE key (a Worker secret — paste it into
   `wrangler secret put VAPID_PRIVATE`, never commit it). */
import { webcrypto } from 'node:crypto';

const pair = await webcrypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
const pubRaw = new Uint8Array(await webcrypto.subtle.exportKey('raw', pair.publicKey));
const jwk = await webcrypto.subtle.exportKey('jwk', pair.privateKey);
const b64u = (u) => Buffer.from(u).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

console.log('VAPID_PUBLIC (put in js/push.js AND wrangler.toml [vars]):');
console.log('  ' + b64u(pubRaw));
console.log('');
console.log('VAPID_PRIVATE (run: ./node_modules/.bin/wrangler secret put VAPID_PRIVATE — paste this, never commit):');
console.log('  ' + jwk.d);
