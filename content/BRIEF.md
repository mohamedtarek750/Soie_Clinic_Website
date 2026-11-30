# Content brief for Soie Clinics generated pages

You write JSON content files that a build script turns into HTML pages (English + Arabic).
The clinic: "Soie Clinics", an aesthetic, dental and wellness clinic in Cairo, Egypt with two
branches: New Cairo and Mohandessin (Mohandseen). Arabic brand name: "عيادات سواي".
Arabic district names: "القاهرة الجديدة" and "المهندسين".

## HARD RULES
- Never invent facts about the clinic: no doctor names, no prices, no statistics, no ratings,
  no licence numbers, no claims of awards, no "X% of patients", no device counts you were not given.
- Never state specific device brands for a page unless the existing page/device catalogue says so.
  Known devices at the clinic: Cutera excel HR (laser hair removal), FineXel fractional CO2 laser,
  INDIBA Deep Care (radiofrequency body/face). Only mention them where relevant.
- Medical copy must be cautious and accurate: no guaranteed results, no "painless", no "permanent"
  (say "long-term reduction"), no "safe for everyone". Always say suitability is decided "after assessment".
  Give typical ranges only when they are well-established general medical knowledge, phrase as
  "often", "usually", "typically", and say the plan is confirmed at consultation.
- Plain, warm, direct English (UK spelling). No em dashes or en dashes anywhere (use commas, colons, periods).
  No hype words (vibrant, transform, unlock, journey, elevate, seamless, cutting-edge, world-class).
- Arabic: clear natural Modern Standard Arabic, written as if originally Arabic, not word-for-word.
  Do not mix English words into Arabic sentences, except unavoidable brand/device names
  (INDIBA, Cutera excel HR, FineXel, Botox may be "البوتوكس").
- The "en" and "ar" objects MUST have identical structure: same keys, same number of sections,
  same number of items in every list, same number of paragraphs, same 8 FAQs in the same order.
  Item i in Arabic is the translation of item i in English.
- Each string is plain text (no HTML). Keep each paragraph under ~70 words.

## SERVICE / DEVICE PAGE SCHEMA  (write to content/pages/<slug>.json)
{
  "slug": "<slug>",
  "kind": "service" | "device",
  "procedureType": "NoninvasiveProcedure" | "PercutaneousProcedure" | "SurgicalProcedure" | "TherapeuticProcedure",
  "en": {
    "title": "<= 60 chars, ends with ' | Soie Clinics'",
    "description": "140-160 chars meta description",
    "h1": "Treatment name + ' in New Cairo & Mohandessin'",
    "tagline": "one short line (keep the existing page's lede if there is one)",
    "answer": "2 to 3 sentences: what it is, who it suits, typical number of sessions and session duration, confirmed after assessment",
    "procedureName": "short canonical name, e.g. 'Laser hair removal'",
    "sections": [
      {"h2": "How it works", "paras": ["...", "..."]},
      {"h2": "Who it is suitable for", "list": ["...", "...", "..."]},
      {"h2": "Who it may not suit", "list": ["...", "...", "..."]},
      {"h2": "Sessions and duration", "paras": ["..."]},
      {"h2": "How to prepare", "list": ["...", "..."]},
      {"h2": "Aftercare", "list": ["...", "..."]},
      {"h2": "Risks and side effects", "paras": ["..."]}
    ],
    "faqs": [ {"q": "...", "a": "..."}  x exactly 8 ]
  },
  "ar": { identical structure, Arabic }
}
Use exactly those 7 sections in that order (headings may be phrased naturally but keep the meaning).
FAQs: real questions patients ask (cost: say "Prices depend on the area and plan; message the branch
for current prices." never a number). One FAQ should be about which branch offers it only if known;
otherwise skip branch questions.

## BLOG ARTICLE SCHEMA (write to content/blog/<slug>.json)
{
  "slug": "<slug>",
  "date": "2026-11-30",
  "relatedService": "<service slug path, e.g. /services/laser-hair-removal>",
  "en": {"title": "...", "description": "140-160 chars", "h1": "...", "intro": "2-3 sentence direct answer",
         "sections": [{"h2": "...", "paras": ["..."], "list": ["..."] (optional)} x 4-6],
         "faqs": [{"q","a"} x 4]},
  "ar": identical structure
}
Articles are general education, ~700-900 words EN. End sections with advice to book an assessment.
