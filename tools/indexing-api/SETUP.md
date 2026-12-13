# Google Indexing API — Setup Guide (ConvertFiles)

Ye setup ek baar karna hai. Uske baad `notify.py` se exam pages ke liye
`URL_UPDATED` notifications bheje ja sakenge — roz ke 200 wale quota ke andar.

**Pehle ye samajh lo:** Indexing API sirf un pages ke liye hai jin par
`JobPosting` structured data ho (ya livestream `BroadcastEvent`). Isiliye pehle
exam pages me JobPosting schema aayega (dekho `jobposting-schema.md`), phir hi
un URLs par notification bhejna niyam ke andar hai. Notification ka HTTP 200
matlab sirf "Google jald recrawl ki koshish kar sakta hai" hai — indexing ki
koi guarantee nahi hoti.

Har step ke aage likha hai ki wo **kise** karna hai:
- **[Yogesh]** — sirf Yogesh kar sakta hai (uska Google account / uski pehchaan).
- **[Muse — browser]** — Muse Yogesh ke signed-in browser se kar sakti hai.
- **[Muse — VM]** — Muse is machine par kar sakti hai.

Account hamesha sirf `your.yogeshbisht@gmail.com` use hoga (ConvertFiles ka
saara Google kaam isi account par hai).

---

## Step 1 — Google Cloud project banao  [Muse — browser]

1. Google Cloud Console kholo (console.cloud.google.com) —
   `your.yogeshbisht@gmail.com` se signed in.
2. Upar project selector → **New Project**.
3. Naam: `convertfiles-indexing` (ya jo bhi saaf naam). Organization: None.
4. **Create**.

> Note: Indexing API bilkul free hai; billing setup ki zarurat nahi padti.

## Step 2 — Indexing API enable karo  [Muse — browser]

1. Usi project me **APIs & Services → Library** kholo.
2. "Indexing API" search karke kholo → **Enable**.
   (Ya Google ke official setup tool se — project banana + API enable dono
   guided tareeke se ho jata hai; link official prereqs page par hai:
   https://developers.google.com/search/apis/indexing-api/v3/prereqs)

## Step 3 — Service account + JSON key banao  [Muse — browser]

1. **IAM & Admin → Service Accounts → Create Service Account**.
2. Naam: `cf-indexing` — isse email bane ga kuch is tarah:
   `cf-indexing@convertfiles-indexing.iam.gserviceaccount.com`
   (asal email jo bane, use note kar lo — Step 4 me wahi lagega. Wahi email
   key file ke `client_email` field me bhi hota hai.)
3. "Service account permissions" wala step **optional** hai — khaali chhod kar
   Continue karo. Grant-users wala step bhi skip karo.
4. Service account khulne par **Keys** tab → **Add Key → Create new key** →
   type **JSON** → **Create**.
5. Ek JSON file download hogi. **Ye file hi private key hai — iski doosri copy
   Google ke paas nahi hoti.** Kho gayi to nayi key banani padegi.

## Step 4 — Service account ko Search Console me OWNER jodo  [Muse — browser]

Ye step sabse zyada bhoola jata hai, aur iske bina har API call **403
"Failed to verify the URL ownership"** degi. Dhyaan do: ye aam "Users and
permissions" wala user jodna NAHI hai — **delegated owner** jodna hai.

1. Search Console kholo, property chuno: **sc-domain:convertfiles.in**
   (hamari property pehle se verified hai — dobara verify nahi karna).
2. **Settings → Users and permissions** me jaakar **Verified owner** list
   dekho — wahan **Add an owner** par click karo.
   (Google ke official prereqs page ke shabdon me: property kholo →
   Verified owner list → "Add an owner".)
3. Service account ka poora email (Step 3 wala, `...iam.gserviceaccount.com`)
   daal kar save karo.

## Step 5 — JSON key file ko surakshit rakho  [Yogesh deta hai → Muse rakhti hai]

- Key file Yogesh ke browser se download hogi. Use Muse ko file ke roop me
  bhejna hai (chat me paste NAHI — file attach karke), jaise token.txt bhejte ho.
- Muse use repo ke **bahar** rakhegi, is path par:
  `~/keys/cf-indexing-sa.json` (permissions sirf owner-read).
- **Repo me ye file KABHI commit nahi hogi.** Extra suraksha ke liye
  `.gitignore` me ye patterns jodne ki sifarish hai (ye sirf note hai — is
  groundwork ke saath `.gitignore` nahi badla gaya hai):
  ```
  *service-account*.json
  *service_account*.json
  tools/indexing-api/*.json
  ```
- Key kahin leak ho jaye to turant Cloud Console → Service Accounts → Keys me
  jaakar use delete karke nayi banao.

## Step 6 — Script chalao  [Muse — VM]

Ek baar ki taiyaari (is VM par):
```bash
pip install google-auth requests
```

Roz ka istemal:
```bash
cd ~/workspace/convertfiles/tools/indexing-api

# Key env variable se:
export GOOGLE_APPLICATION_CREDENTIALS=~/keys/cf-indexing-sa.json

# Kuch URLs seedha:
python3 notify.py https://convertfiles.in/exam-forms/jk-bank-apprentice-2026/

# Ya file se (roz ke naye + pending URLs ke liye):
python3 notify.py --file urls.txt
```

Har URL ke saamne HTTP status print hoga: `200` = safal.

## Aam galtiyaan

| Lakshan | Wajah | Ilaaj |
|---|---|---|
| `403 Failed to verify the URL ownership` | Service account property ka owner nahi hai | Step 4 dobara check karo — delegated owner joda hai ya sirf aam user? Email `client_email` se match karta hai? |
| `429` / quota error | Roz ka 200 publish quota khatm | Quota midnight Pacific Time (≈ dopahar 1:30 IST) par reset hota hai; baaki URLs kal bhejo. |
| `400` invalid URL | URL poora (https:// ke saath) nahi diya, ya URL is property ke bahar ka hai | Sirf convertfiles.in ke poore URLs bhejo. |
| `401` | Galat scope ya kharab key | Script scope `https://www.googleapis.com/auth/indexing` hi use karti hai; key file sahi hai ya nahi, check karo. |

## Ek zaroori chetaavni (Google ke Sept 2026 doc-clarification se)

Google ne September 2026 me apne docs saaf kiye hain: default 200/day quota ko
wo "onboarding aur submission testing" ke liye batata hai aur asal istemal ke
liye approval/quota ka zikr karta hai; saath hi submissions spam-detection ke
under hain aur **quota ko todne ki koshish (jaise multiple accounts) par API
access band ho sakta hai**. Isiliye:
- Sirf asli JobPosting wale exam pages hi bhejenge, saari site nahi.
- Roz 200 ki limit ke andar rahenge, priority (last date) ke kram me.
- Agar Google approval maangta hai to wahi sahi raasta hoga — koi jugaad nahi.

## Sources (sirf official Google documentation)

- Prerequisites: https://developers.google.com/search/apis/indexing-api/v3/prereqs
- Using the API: https://developers.google.com/search/apis/indexing-api/v3/using-api
- Quota & pricing: https://developers.google.com/search/apis/indexing-api/v3/quota-pricing
- Quickstart: https://developers.google.com/search/apis/indexing-api/v3/quickstart
