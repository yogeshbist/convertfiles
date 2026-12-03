# Web Push (ghanti) — one-time deploy checklist

Everything is built: the bell UI on every page (`build.py` injects it,
`js/push.js` drives it), push handlers in the existing service worker
(`pages/sw.js`), and the Worker endpoints (`/push/subscribe`,
`/push/unsubscribe`, `/push/count`, `/push/send` in `api/src/index.js`)
with subscriptions in D1 (`push_subs` table in `api/schema.sql`).

What remains needs a logged-in wrangler once (the VM has no Cloudflare
auth). From `api/`:

1. `./node_modules/.bin/wrangler login`
2. `node gen-vapid.mjs` — note both keys.
3. Put the PUBLIC key in two places:
   - `js/push.js`: replace `__CF_VAPID_PUBLIC__`
   - `api/wrangler.toml` `[vars]`: add `VAPID_PUBLIC = "<public key>"`
   Then run `python3 build.py` in the repo root and commit + push the site.
4. `./node_modules/.bin/wrangler secret put VAPID_PRIVATE` — paste the
   private key from step 2. Never commit it anywhere.
5. `./node_modules/.bin/wrangler d1 execute convertfiles --remote --file schema.sql`
   (creates the push_subs table; the file is idempotent)
6. `./node_modules/.bin/wrangler deploy`
7. Test: open convertfiles.in, tap the bell, allow notifications; then
   `POST /push/send` with the admin token:
   `{"topic":"new","title":"Test alert","body":"Ghanti baj gayi!","url":"/exam-forms/"}`
   The notification should arrive within seconds.
8. Sanity: `GET /push/count` (admin) shows the subscriber tallies.

Notes:
- iOS Safari only supports Web Push after the site is added to the home
  screen (iOS 16.4+); the bell hides itself where PushManager is absent.
- Sending routine: new exam → topic `new`; an exam closing tomorrow →
  topic `lastdate`; a result declared → topic `results`. Dead endpoints
  (404/410) are pruned automatically by /push/send.
- The crypto is verified offline by `node test-push.mjs` (VAPID JWT
  signature + RFC 8291 payload round-trip).
