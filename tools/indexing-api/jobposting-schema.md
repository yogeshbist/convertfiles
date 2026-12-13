# JobPosting Schema — Exam Pages ke liye

Indexing API sirf un pages ko accept karta hai jin par `JobPosting`
structured data ho. Isiliye har **khule (open)** exam page ke `<head>` me ek
JobPosting JSON-LD block jayega. Neeche ek asal exam —
**jk-bank-apprentice-2026** — ke `content/exams.json` data se bhara hua
poora namuna hai.

## Namuna (jk-bank-apprentice-2026)

```html
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "JobPosting",
  "title": "Apprentice (Customer Service Associate – Financial Services)",
  "description": "614 apprentice posts (J&K 579 + Ladakh 35) in Jammu & Kashmir Bank under the Apprentices Act, 1961; online registration 7–26 December 2026 in TWO stages (NAPS portal 7–21 Dec, then Additional Application Form 22–26 Dec); graduates only, age 20–28, J&K/Ladakh domicile; stipend ₹12,300/month; 12-month training; no written exam.",
  "identifier": {
    "@type": "PropertyValue",
    "name": "Jammu & Kashmir Bank (J&K Bank)",
    "value": "JKB/HR/Rectt/2026-523"
  },
  "datePosted": "2026-12-02",
  "validThrough": "2026-12-26",
  "employmentType": "TEMPORARY",
  "hiringOrganization": {
    "@type": "Organization",
    "name": "Jammu & Kashmir Bank (J&K Bank)",
    "sameAs": "https://jkb.bank.in/"
  },
  "jobLocation": [
    {
      "@type": "Place",
      "address": {
        "@type": "PostalAddress",
        "addressRegion": "Jammu & Kashmir",
        "addressCountry": "IN"
      }
    },
    {
      "@type": "Place",
      "address": {
        "@type": "PostalAddress",
        "addressRegion": "Ladakh",
        "addressCountry": "IN"
      }
    }
  ],
  "baseSalary": {
    "@type": "MonetaryAmount",
    "currency": "INR",
    "value": {
      "@type": "QuantitativeValue",
      "value": 12300,
      "unitText": "MONTH"
    }
  },
  "totalJobOpenings": 614,
  "url": "https://convertfiles.in/exam-forms/jk-bank-apprentice-2026/",
  "directApply": false
}
</script>
```

## Field-by-field — data kahan se aata hai (exams.json se)

| Schema field | exams.json ka source | Is namune me |
|---|---|---|
| `title` | Asal pad ka naam (notification se; yahan NAPS opportunity ka naam) | Apprentice (Customer Service Associate – Financial Services) |
| `description` | `en.tagline` | Tagline jaisa ka taisa |
| `identifier.value` | `advt` me se vigyapan sankhya | `JKB/HR/Rectt/2026-523` |
| `identifier.name` | `board_en` | Jammu & Kashmir Bank (J&K Bank) |
| `datePosted` | `advt` me di gayi notification date (na mile to `dates.apply_start`) | 2026-12-02 |
| `validThrough` | `dates.apply_end` | 2026-12-26 |
| `hiringOrganization.name` | `board_en` | Jammu & Kashmir Bank (J&K Bank) |
| `hiringOrganization.sameAs` | `links.site` | https://jkb.bank.in/ |
| `jobLocation` | Exam ke rajya/kshetra; default desh `IN` | J&K + Ladakh |
| `employmentType` | Kaam ki prakriti se — permanent naukri: `FULL_TIME`; apprenticeship/fixed-term: `TEMPORARY` | TEMPORARY (12-mahine ki apprenticeship; description me saaf likha hai ki ye permanent job NAHI hai) |
| `baseSalary` | Stipend/salary jab notification me saaf ho | ₹12,300/month |
| `totalJobOpenings` | `posts` | 614 |
| `url` | Page ka apna canonical URL | https://convertfiles.in/exam-forms/jk-bank-apprentice-2026/ |
| `directApply` | Hamesha `false` — ConvertFiles par form NAHI bhara jata, apply hamesha sarkari portal par hota hai | false |

## build.py me ye kahan emit hoga (sirf varnan — code nahi badla gaya)

**UPDATE 10 Dec 2026 (shaam): implement ho gaya — commit `31300a8dd`.**
`build.py` me `jobposting_ld(e, lang)` helper hai (sirf structured fields:
name, tagline, board_en, advt, apply_start/end, posts, links.site) aur
`exam_detail()` me `_stage == 'open'` hone par hi judta hai — 141 open
exams × EN+HI = **282 pages**, sab parse hote hain. Hand-sample se do
farq jaanboojh kar: `title` = page ka exam naam (H1 se mel), `datePosted`
= `apply_start` (advt text se date nikaalna generic nahi ho sakta);
`employmentType` / `baseSalary` / region chhode gaye hain kyunki
exams.json me wo structured nahi hain — `jobLocation` sirf country IN
hai. Closed pages par JobPosting kabhi nahi.

- Exam detail page `build.py` ke `exam_detail(e, lang)` function se banta hai.
  Wahan page ka `<head>` is line se taiyaar hota hai:
  `page_meta(title, desc, path, extra_meta=exam_hreflang(e), jsonld=[crumb_ld, faq_ld])`
- `page_meta()` (build.py, lagbhag line 201) `jsonld` list ke har block ko
  `json.dumps()` karke `<script type="application/ld+json">…</script>` ke roop
  me `<head>` me daal deta hai — bilkul waise hi jaise abhi BreadcrumbList aur
  FAQPage ja rahe hain.
- To kaam bas itna hoga: `exam_detail()` ke andar exam dict `e` se ek
  `jobposting_ld` dict banao (upar wale mapping se) aur use usi list me jod do:
  `jsonld=[crumb_ld, faq_ld, jobposting_ld]`.
- **Shartein:**
  - Sirf **open** exams par lage (jin par apply chal raha hai). Result-awaited /
    result-out pages par NAHI — band ho chuki naukri ka JobPosting rakhna
    Google ke niyamon ke khilaf hai, aur `validThrough` beet jane ke baad
    block hatana hoga.
  - EN aur HI dono versions ke `<head>` me wahi block jayega (har page ka
    `url` usi version ka canonical hoga).
  - Schema ka data page par dikhne wale data se **hamesha mel** khayega —
    title, dates, posts aur board ka naam page par maujood hain hi.

## identifier / url — pakka niyam

- `url` = usi exam page ka canonical URL
  (`https://convertfiles.in/exam-forms/<slug>/`, HI ke liye `/hi/exam-forms/<slug>/`).
- `identifier` = ek `PropertyValue`, jisme `name` = board ka naam aur
  `value` = official vigyapan sankhya (advt number) — taaki har posting
  duniya-bhar me alag pehchani ja sake.
