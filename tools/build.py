#!/usr/bin/env python3
"""Build Soie Clinics pages.

  python3 tools/build.py          # regenerate everything (EN + /ar/ + sitemap + llms.txt)

Sources of truth
  site-data.json          brand, branches, hours (unknown facts are null + TODO)
  content/meta.json       title/description of hand-written pages (captured by migrate.py)
  content/pages/*.json    service and device copy, EN + AR with identical structure
  content/blog/*.json     articles, EN + AR
  content/reviews.json    transcribed review screenshots
  i18n-ar.js              hand-written Arabic for the existing page chrome and copy

English pages are edited in place between <!--GEN:x--> markers; new pages are
created from the shell of services/laser.html. Every Arabic page under /ar/ is
generated from its English page: text nodes and a few attributes are translated
with the dictionary (i18n-ar.js + the generated i18n-ar-content.js), so the two
languages cannot drift apart. Missing translations are listed at the end.
"""
import html as H
import json
import re
import subprocess
import sys
import datetime
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = json.loads((ROOT / "site-data.json").read_text())
BRAND = SITE["brand"]
ORIGIN = BRAND["url"]
TODAY = "2026-11-30"
TODAY_EN = "30 November 2026"
TODAY_AR = "30 نوفمبر 2026"
ORG_ID = ORIGIN + "/#organization"

# ---------------------------------------------------------------- dictionary
def load_dictionary():
    src = (ROOT / "i18n-ar.js").read_text(encoding="utf-8")
    body = src[src.index("{"): src.rindex("}") + 1]
    body = re.sub(r",\s*}", "}", body)
    return json.loads(body)


BASE_DICT = load_dictionary()
PAIRS = {}          # generated English -> Arabic pairs (written to i18n-ar-content.js)
MISSING = {}        # untranslated English text seen while building Arabic pages


def pair(en, ar):
    if en and ar and en != ar:
        PAIRS[norm(en)] = ar
    return en


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def dictionary():
    d = dict(BASE_DICT)
    d.update(PAIRS)
    return d


# ---------------------------------------------------------------- text rules
def en_text_rules(s):
    """One spelling for the brand and for each address, applied to visible English text."""
    s = re.sub(r"Soie Clinic(?!s)", "Soie Clinics", s)
    s = s.replace("41st Lebanon St", "41 Lebanon Street")
    s = re.sub(r"(?<!Mohandessin \()Mohandseen(?!\))", "Mohandessin (Mohandseen)", s)
    return s


def e(s):
    return H.escape(s, quote=True)


# ---------------------------------------------------------------- page registry
def url_ar(url):
    return "/ar" if url == "/" else "/ar" + url


def abs_url(url):
    return ORIGIN + url


def out_path(url, lang):
    """File that serves a URL (cleanUrls: /x -> x.html, dir pages -> x/index.html)."""
    base = ROOT / "ar" if lang == "ar" else ROOT
    if url == "/":
        return base / "index.html"
    p = url.strip("/")
    if p in ("devices", "blog") or p.startswith("devices/"):
        return base / p / "index.html"
    return base / (p + ".html")


SERVICE_DEVICE = {
    "laser-hair-removal": "cutera-excel-hr",
    "laser": "finexel-fractional-co2",
    "body-contouring": "indiba-deep-care",
}
DEVICE_SERVICES = {
    "cutera-excel-hr": ["laser-hair-removal"],
    "finexel-fractional-co2": ["laser"],
    "indiba-deep-care": ["body-contouring", "cellulite-treatment"],
}
NEW_SERVICE_HERO = {
    "laser-hair-removal": "/assets/videos/posters/cutera-excel-hr.jpg",
    "lymphatic-drainage": "/assets/videos/posters/bg-body-contouring.jpg",
    # no real clinic photo: silk band header (redesign 5.2), no stock or generated model images
    "nutrition": None, "cellulite-treatment": None, "dental-implants": None,
    "orthodontics": None, "plastic-surgery": None,
}

CONTENT = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "content" / "pages").glob("*.json"))}
BLOG = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "content" / "blog").glob("*.json"))}
META = json.loads((ROOT / "content" / "meta.json").read_text())
REVIEWS = json.loads((ROOT / "content" / "reviews.json").read_text())
CASES = json.loads((ROOT / "content" / "before-after.json").read_text())

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر",
             "أكتوبر", "نوفمبر", "ديسمبر"]


def date_text(iso):
    """'2026-11-30' -> '30 November 2026' (and its Arabic pair)."""
    y, m, d = (int(x) for x in iso.split("-"))
    en = f"{d} {MONTHS_EN[m - 1]} {y}"
    pair(en, f"{d} {MONTHS_AR[m - 1]} {y}")
    return en


# A displayed review must never name a doctor. English: "Dr"/"Doctor" followed by a capitalised
# word. Arabic: "دكتور"/"دكتورة" (with or without "ال") followed by a word that is not one of the
# ordinary words reviews put after it ("الدكتور متعاون" is fine, "دكتور عمر" is not).
DOCTOR_EN = re.compile(r"\b(?:Dr|Doctor)\.?\s+[A-Z][\w'’-]+")
DOCTOR_AR = re.compile(r"(?<![\u0600-\u06FF])(?:[وبلف]?ال)?دكتور[ةه]?\s+([\u0600-\u06FF]+)")
DOCTOR_AR_WORDS = {"متعاون", "متعاونة", "محترف", "محترفة", "ممتاز", "ممتازة", "كان", "كانت", "جدا", "جدًا",
                   "شاطر", "شاطرة", "لطيف", "لطيفة", "و", "في", "على", "من"}


def names_doctor(text):
    if DOCTOR_EN.search(text or ""):
        return True
    return any(m.group(1) not in DOCTOR_AR_WORDS for m in DOCTOR_AR.finditer(text or ""))


def displayed_reviews():
    """Reviews that may appear on the site: Google reviews with text, not withheld, naming no doctor.
    The build stops if one that would be shown names a doctor."""
    out = []
    for r in REVIEWS:
        if not r["text"] or r["source"] != "Google" or r.get("names_doctor") or r.get("display") is False:
            continue
        for k in ("text", "text_en", "text_ar"):
            if names_doctor(r.get(k)):
                raise SystemExit(f"review {r['image']} names a doctor in {k}; set names_doctor to true to withhold it")
        out.append(r)
    return out


def service_name(slug, lang="en"):
    c = CONTENT.get(slug)
    return c[lang]["procedureName"] if c else slug


# ---------------------------------------------------------------- html helpers
def tick_list(items):
    return '<ul class="ticks">' + "".join(
        f'<li data-reveal><span class="tick" aria-hidden="true"></span> <span>{e(i)}</span></li>' for i in items) + "</ul>"


def reviewed_line(date=None):
    """'Reviewed by ... · Last updated <date>'. The date is the review date stored in the data
    (content/pages/*.json last_reviewed, content/blog/*.json reviewed_date), never the build date."""
    pair("Reviewed by the Soie Clinics medical team", "راجعه الفريق الطبي في عيادات سواي")
    pair("Last updated", "آخر تحديث")
    when = (f' <span aria-hidden="true">·</span> <span>Last updated</span> <time datetime="{date}">{date_text(date)}</time>'
            if date else "")
    return f'<p class="reviewed"><span>Reviewed by the Soie Clinics medical team</span>{when}</p>'


def faq_block(en_faqs, ar_faqs, title="Frequently asked questions"):
    pair("Frequently asked questions", "الأسئلة الشائعة")
    out = [f"<h2>{e(title)}</h2>", '<div class="acc">']
    for q, qa in zip(en_faqs, ar_faqs):
        pair(q["q"], qa["q"]); pair(q["a"], qa["a"])
        out.append(f'<details data-reveal><summary>{e(q["q"])}</summary><div class="acc__a">{e(q["a"])}</div></details>')
    out.append("</div>")
    return "\n".join(out)


def sections_html(en, ar):
    out = []
    static_idx = (2, 6) if len(en["sections"]) == 7 else ()
    for n, (s, sa) in enumerate(zip(en["sections"], ar["sections"])):
        pair(s["h2"], sa["h2"])
        out.append(f'<h2>{e(s["h2"])}</h2>')
        cls = ' class="is-static"' if n in static_idx else ""
        for p, pa in zip(s.get("paras", []), sa.get("paras", [])):
            pair(p, pa)
            out.append(f"<p{cls} data-reveal>{e(p)}</p>")
        if s.get("list"):
            for i, ia in zip(s["list"], sa["list"]):
                pair(i, ia)
            lst = tick_list(s["list"])
            out.append(lst.replace('<ul class="ticks">', '<ul class="ticks is-static">', 1) if n in static_idx else lst)
    return "\n".join(out)


def link_arrow(href, text):
    return (f'<a class="text-link" href="{href}">{e(text)} <svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M4 12h15m-6-6 6 6-6 6" fill="none" stroke="currentColor" stroke-width="1.3" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg></a>')


def related_links(slug, kind):
    pair("Related pages", "صفحات ذات صلة")
    links = []
    if kind == "service":
        dev = SERVICE_DEVICE.get(slug)
        if dev:
            name = CONTENT[dev]["en"]["procedureName"]
            pair(f"The device we use: {name}", f"الجهاز المستخدم: {CONTENT[dev]['ar']['procedureName']}")
            links.append(link_arrow(f"/devices/{dev}", f"The device we use: {name}"))
        if slug == "laser":
            links.append(link_arrow("/services/laser-hair-removal", "Laser hair removal"))
            pair("Laser hair removal", CONTENT["laser-hair-removal"]["ar"]["procedureName"])
        if slug == "laser-hair-removal":
            links.append(link_arrow("/services/laser", "Laser treatments for skin"))
            pair("Laser treatments for skin", "علاجات الليزر للبشرة")
    else:
        for s in DEVICE_SERVICES.get(slug, []):
            name = CONTENT[s]["en"]["procedureName"]
            pair(name, CONTENT[s]["ar"]["procedureName"])
            links.append(link_arrow(f"/services/{s}", name))
    for br in SITE["branches"]:
        if kind == "device" or slug in br["services"]:
            label = f"Soie Clinics {br.get('name_short_en', br['name_en'])} branch"
            pair(label, f"فرع {br['name_ar']}")
            links.append(link_arrow(f"/branches/{br['id']}", label))
    return '<h2>Related pages</h2><div class="device-related__links">' + "".join(links) + "</div>"


STEPS = [
    ("Consultation and assessment.", "We check your concerns, medical history and goals before suggesting treatment.",
     "الاستشارة والتقييم.", "نراجع ما ترغب في تحسينه وتاريخك الصحي وأهدافك قبل اقتراح العلاج."),
    ("A personal plan.", "We explain the treatment options, likely results, possible side effects and cost before you decide.", None, None),
    ("The treatment itself.", "We talk you through the session and check how you feel as we go.", None, None),
    ("Aftercare and follow up.", "We explain how to care for the treated area and when to contact us or return for a review.", None, None),
]


def steps_html():
    pair("The treatment process", BASE_DICT.get("The treatment process", "خطوات العلاج"))
    items = []
    for a, b, a_ar, b_ar in STEPS:
        if a_ar:
            pair(a, a_ar); pair(b, b_ar)
        items.append(f"<li><strong>{e(a)}</strong> {e(b)}</li>")
    return '<h2>The treatment process</h2>\n<ol class="mini-steps">' + "".join(items) + "</ol>"


def related_reading(url):
    """Articles that list this page in their relatedReading (content/blog/*.json)."""
    arts = [b for b in BLOG.values() if url in b.get("relatedReading", [])]
    if not arts:
        return ""
    pair("Related reading", "مقالات ذات صلة")
    links = []
    for b in arts:
        pair(b["en"]["title"], b["ar"]["title"])
        links.append(link_arrow(f"/blog/{b['slug']}", b["en"]["title"]))
    return '<h2>Related reading</h2><div class="device-related__links">' + "".join(links) + "</div>"


RV_TAGGED_TEXT = [("What clients say", "ما يقوله عملاؤنا"), ("Google review", "تقييم على جوجل"),
                  ("WhatsApp message", "رسالة على واتساب")]
RV_LIMIT = {"branch": 6, "service": 4}


def tagged_reviews(kind, key, lang="en"):
    """Reviews tagged in content/reviews.json for one branch (branch) or one service (services).
    Text in the HTML, a source label, no review schema and no auto-advance. Nothing when none is tagged.
    The Arabic page re-renders the region so reviews in Arabic come first there."""
    for en_, ar_ in RV_TAGGED_TEXT:
        pair(en_, ar_)
    if kind == "branch":
        rs = [r for r in displayed_reviews() if r.get("branch") == key]
    else:
        rs = [r for r in displayed_reviews() if key in (r.get("services") or [])]
    rs = sorted(rs, key=lambda r: (r["lang"] != lang, len(r["text"])))[:RV_LIMIT[kind]]
    inner = ""
    if rs:
        items = []
        for r in rs:
            src = "Google review" if r["source"] == "Google" else "WhatsApp message"
            items.append(f'<article class="rv-item" dir="{"rtl" if r["lang"] == "ar" else "ltr"}" data-lang="{r["lang"]}">'
                         f'<blockquote class="rv-item__quote" lang="{r["lang"]}" data-i18n-ignore><p>{e(r["text"])}</p></blockquote>'
                         f'<p class="rv-item__src">{src}</p></article>')
        inner = ('<h2>What clients say</h2>'
                 f'<div class="rv-tagged" data-rv-kind="{kind}" data-rv-key="{key}">' + "".join(items) + "</div>")
    return f'<!--GEN:rv-tagged {kind}={key}-->{inner}<!--/GEN:rv-tagged-->'


RV_TAGGED_REGION = re.compile(r"<!--GEN:rv-tagged (\w+)=([\w-]+)-->.*?<!--/GEN:rv-tagged-->", re.S)


def content_body(slug):
    c = CONTENT[slug]
    en, ar = c["en"], c["ar"]
    pair(en["answer"], ar["answer"])
    url = f"/services/{slug}" if c["kind"] == "service" else f"/devices/{slug}"
    return "\n".join([
        f'<p class="svc__answer" data-reveal>{e(en["answer"])}</p>',
        reviewed_line(c["last_reviewed"]),
        steps_html() if c["kind"] == "service" else "",
        sections_html(en, ar),
        tagged_reviews("service", slug) if c["kind"] == "service" else "",
        related_reading(url),
        related_links(slug, c["kind"]),
        faq_block(en["faqs"], ar["faqs"]),
    ])


def hero_html(slug, device=False):
    c = CONTENT[slug]
    en, ar = c["en"], c["ar"]
    pair(en["h1"], ar["h1"]); pair(en["tagline"], ar["tagline"])
    cls = "page-hero__title page-hero__title--long"
    attrs = '' if device else ' data-reveal data-reveal-delay="1"'
    lede = '' if device else ' data-reveal data-reveal-delay="2"'
    return (f'<h1 class="{cls}"{attrs}>{e(en["h1"])}</h1>\n'
            f'        <p class="page-hero__lede"{lede}>{e(en["tagline"])}</p>')


def replace_region(html, name, inner):
    pat = re.compile(rf"<!--GEN:{name}-->.*?<!--/GEN:{name}-->", re.S)
    if not pat.search(html):
        raise SystemExit(f"marker GEN:{name} missing")
    return pat.sub(lambda m: f"<!--GEN:{name}-->{inner}<!--/GEN:{name}-->", html, count=1)


# ---------------------------------------------------------------- shared chrome
def footer_branches():
    pair("Branches", "الفروع")
    pair("Call", "اتصال")
    out = ["<h4>Branches</h4>"]
    for b in SITE["branches"]:
        name = b.get("name_short_en", b["name_en"])
        pair(b["name_en"], b["name_ar"]); pair(name, b["name_ar"]); pair(b["street_en"], b["street_ar"])
        out.append(f'<p><a href="/branches/{b["id"]}"><strong>{e(b["name_en"])}</strong></a><br />{e(b["street_en"])}<br />'
                   f'<a href="tel:{b["phone"]}">Call</a> · '
                   f'<a href="https://wa.me/{b["whatsapp"]}" target="_blank" rel="noopener noreferrer">WhatsApp →</a></p>')
    return "".join(out)


def shell():
    """Header/footer of an existing page, used for generated pages."""
    src = (ROOT / "services" / "laser.html").read_text(encoding="utf-8")
    head, rest = src.split('<main id="main">', 1)
    _, tail = rest.split("</main>", 1)
    head = head.replace(' is-active"', '"').replace(' aria-current="page"', "")
    return head, tail


def page_hero(crumbs, eyebrow, h1, lede, image):
    pair(eyebrow, eyebrow_ar(eyebrow))
    crumb = '<a href="/">Home</a>'
    for href, label in crumbs[:-1]:
        crumb += f' <span class="crumbs__sep">·</span> <a href="{href}">{e(label)}</a>'
    crumb += f' <span class="crumbs__sep">·</span> <span>{e(crumbs[-1][1])}</span>'
    img = ""
    if image:
        img = (f'<div class="page-hero__art" aria-hidden="true"><img class="hero-bg__media" src="{image}" alt="" '
               f'width="1200" height="750" decoding="async" fetchpriority="high" /></div>')
    return f'''<section class="page-hero">
      {img}
      <div class="container">
        <nav class="crumbs" aria-label="Breadcrumb" data-reveal>{crumb}</nav>
        <p class="eyebrow" data-reveal style="margin-top:1.6rem"><span class="eyebrow__dot"></span> {e(eyebrow)}</p>
        <h1 class="page-hero__title page-hero__title--long" data-reveal data-reveal-delay="1">{e(h1)}</h1>
        <p class="page-hero__lede" data-reveal data-reveal-delay="2">{e(lede)}</p>
        {THREAD}
      </div>
    </section>'''


THREAD = ('<svg class="page-hero__thread" viewBox="0 0 420 20" preserveAspectRatio="none" aria-hidden="true">'
          '<path d="M4 12 C 120 -4, 300 22, 416 8" fill="none" stroke-width="1.6" stroke-linecap="round"/></svg>')

EYEBROWS = {"Treatment": "العلاج", "Branch": "الفرع", "Soie Clinics journal": "مدونة عيادات سواي",
            "Article": "مقال", "Pending medical review": "بانتظار المراجعة الطبية"}


def eyebrow_ar(s):
    return EYEBROWS.get(s, s)


def cta_band(title, sub):
    pair("Book your appointment", "احجز موعدك")
    return f'''<section class="section cta-band">
      <div class="container">
        <h2 class="cta-band__title" data-reveal>{e(title)}</h2>
        <p class="cta-band__sub" data-reveal>{e(sub)}</p>
        <div class="cta-band__actions" data-reveal>
          <a href="/book" class="btn btn--gold btn--lg">Book your appointment</a>
        </div>
      </div>
    </section>'''


def write_page(url, main_html):
    head, tail = shell()
    html = head + '<main id="main">\n    ' + main_html + "\n  </main>" + tail
    p = out_path(url, "en")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- generated EN pages
def build_new_service(slug):
    c = CONTENT[slug]
    en, ar = c["en"], c["ar"]
    pair(en["h1"], ar["h1"]); pair(en["tagline"], ar["tagline"]); pair(en["procedureName"], ar["procedureName"])
    pair("Services", "الخدمات")
    pair(f"Book {en['procedureName']}", f"احجز {ar['procedureName']}")
    pair("Book a consultation", "احجز استشارة")
    pair("A consultation gives you time to ask questions before deciding on treatment.",
         BASE_DICT.get("A consultation gives you time to ask questions before deciding on treatment."))
    title = f"Considering {en['procedureName'].lower()}?"
    pair(title, f"تفكر في {ar['procedureName']}؟")
    sub = "Talk to our team about your concerns. We will assess the options and explain what treatment involves so you can decide."
    main = page_hero([("/services", "Services"), (None, en["procedureName"])], "Treatment", en["h1"], en["tagline"],
                     NEW_SERVICE_HERO.get(slug))
    main += f'''
    <section class="section" style="padding-top:clamp(2.5rem,5vw,4rem)">
      <div class="container svc">
        <div class="svc__body"><!--GEN:body-->{content_body(slug)}<!--/GEN:body--></div>
        <aside class="svc__aside">
          <div class="info-card" data-reveal style="text-align:center">
            <p class="info-card__text" style="margin:0 0 1rem">A consultation gives you time to ask questions before deciding on treatment.</p>
            <a href="/book" class="btn btn--gold" style="width:100%">Book a consultation</a>
          </div>
        </aside>
      </div>
    </section>
    {cta_band(title, sub)}'''
    write_page(f"/services/{slug}", main)


def build_branch(b):
    name = b.get("name_short_en", b["name_en"])
    h1 = f"Soie Clinics {b['name_en']}"
    pair(h1, f"عيادات سواي {b['name_ar']}")
    lede = f"Our {name} branch. Find the address, opening hours, directions and the treatments available."
    pair(lede, f"فرعنا في {b['name_ar']}. ستجد هنا العنوان ومواعيد العمل والاتجاهات والعلاجات المتاحة.")
    for k, v in {"Address": "العنوان", "Phone": "الهاتف", "WhatsApp": "واتساب", "Opening hours": "مواعيد العمل",
                 "Directions": "الاتجاهات", "Treatments at this branch": "العلاجات المتاحة في هذا الفرع",
                 "Map": "الخريطة", "Open in Google Maps": "افتح في خرائط جوجل", "Message the branch": "راسل الفرع",
                 "Book at this branch": "احجز في هذا الفرع", "Branches": "الفروع",
                 "Every day": "يوميًا"}.items():
        pair(k, v)
    pair(b["street_en"], b["street_ar"]); pair(b["locality_en"], b["locality_ar"])
    pair(b["directions_en"], b["directions_ar"]); pair(SITE["hours"]["summary_en"], SITE["hours"]["summary_ar"])
    addr = f"{b['street_en']}, {b['locality_en']}"
    q = b["maps_url"] or f"https://www.google.com/maps/search/?api=1&query={H.escape(addr.replace(' ', '+'))}+Egypt"
    embed_q = (f"{b['lat']},{b['lng']}" if b["lat"] else f"{addr}, Egypt").replace(" ", "+")
    services = "".join(
        f'<li data-reveal><span class="tick" aria-hidden="true"></span> <a href="/services/{s}">{e(service_name(s))}</a></li>'
        for s in b["services"] if s in CONTENT)
    for s in b["services"]:
        if s in CONTENT:
            pair(service_name(s), service_name(s, "ar"))
    pair(f"Book at Soie Clinics {name}", f"احجز في فرع {b['name_ar']}")
    title = f"Visit Soie Clinics {name}"
    pair(title, f"زوروا عيادات سواي في {b['name_ar']}")
    sub = "Message the branch on WhatsApp or choose a time on the booking page."
    pair(sub, "راسل الفرع على واتساب أو اختر موعدًا من صفحة الحجز.")
    main = page_hero([("/contact", "Branches"), (None, name)], "Branch", h1, lede, None)
    main += f'''
    <section class="section" style="padding-top:clamp(2.5rem,5vw,4rem)">
      <div class="container svc">
        <div class="svc__body">
          <h2>Address</h2>
          <p data-reveal>{e(b["street_en"])}</p>
          <p data-reveal>{e(b["locality_en"])}</p>
          <h2>Phone</h2>
          <p data-reveal><a href="tel:{b["phone"]}" dir="ltr">{e(b["phone"])}</a></p>
          <h2>Opening hours</h2>
          <p data-reveal>{e(SITE["hours"]["summary_en"])}</p>
          <h2>Directions</h2>
          <p data-reveal>{e(b["directions_en"])}</p>
          <p data-reveal><a class="text-link" href="{q}" target="_blank" rel="noopener noreferrer">Open in Google Maps</a></p>
          <h2>Map</h2>
          <div class="branch-map" data-reveal><iframe title="Map" src="https://www.google.com/maps?q={embed_q}&amp;output=embed" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe></div>
          <h2>Treatments at this branch</h2>
          <ul class="ticks">{services}</ul>
          {tagged_reviews("branch", b["id"])}
        </div>
        <aside class="svc__aside">
          <div class="info-card" data-reveal style="text-align:center">
            <a href="/book" class="btn btn--gold" style="width:100%">Book at Soie Clinics {e(name)}</a>
            <p class="info-card__text" style="margin:1rem 0 0"><a href="https://wa.me/{b["whatsapp"]}" target="_blank" rel="noopener noreferrer">Message the branch</a></p>
          </div>
        </aside>
      </div>
    </section>
    {cta_band(title, sub)}'''
    write_page(f"/branches/{b['id']}", main)


def article_status(b, card=False):
    """While medical_review_done is false: the 'Pending medical review' label with the article date.
    Once the clinic sets it to true: the reviewed line, dated by reviewed_date when given."""
    if b.get("medical_review_done"):
        return reviewed_line(b.get("reviewed_date"))
    last = "" if card else ' <span>Last updated</span>'
    return (f'<p class="reviewed"><span>Pending medical review</span> <span aria-hidden="true">·</span>{last} '
            f'<time datetime="{b["date"]}">{date_text(b["date"])}</time></p>')


def build_blog():
    pair("Soie Clinics journal", "مدونة عيادات سواي")
    pair("Blog", "المدونة")
    intro = "Plain answers to common questions about treatments at Soie Clinics. Articles are general information, not a diagnosis. Book an assessment for advice about your own skin, body or smile."
    pair(intro, "إجابات واضحة عن الأسئلة الشائعة حول العلاجات في عيادات سواي. المقالات معلومات عامة وليست تشخيصًا، فاحجز تقييمًا للحصول على نصيحة تخص بشرتك أو جسمك أو ابتسامتك.")
    pair("Pending medical review", "بانتظار المراجعة الطبية")
    pair("Read the article", "اقرأ المقال")
    cards = []
    for b in BLOG.values():
        en, ar = b["en"], b["ar"]
        pair(en["title"], ar["title"]); pair(en["description"], ar["description"])
        cards.append(f'<article class="blog-card" data-reveal><h2><a href="/blog/{b["slug"]}">{e(en["title"])}</a></h2>'
                     f'<p>{e(en["description"])}</p>{article_status(b, card=True)}</article>')
    main = page_hero([(None, "Blog")], "Soie Clinics journal", "Soie Clinics journal", intro, None)
    main += f'''
    <section class="section" style="padding-top:clamp(2.5rem,5vw,4rem)">
      <div class="container blog-list">{"".join(cards)}</div>
    </section>'''
    write_page("/blog", main)
    for b in BLOG.values():
        en, ar = b["en"], b["ar"]
        pair(en["h1"], ar["h1"]); pair(en["intro"], ar["intro"])
        pair("This article is general information and is pending review by the Soie Clinics medical team. It is not a diagnosis or a treatment plan.",
             "هذا المقال معلومات عامة، وهو بانتظار مراجعة الفريق الطبي في عيادات سواي، وليس تشخيصًا أو خطة علاج.")
        pair("This article is general information reviewed by the Soie Clinics medical team. It is not a diagnosis or a treatment plan.",
             "هذا المقال معلومات عامة راجعها الفريق الطبي في عيادات سواي، وليس تشخيصًا أو خطة علاج.")
        note = ("This article is general information reviewed by the Soie Clinics medical team. It is not a diagnosis or a treatment plan."
                if b.get("medical_review_done") else
                "This article is general information and is pending review by the Soie Clinics medical team. It is not a diagnosis or a treatment plan.")
        pair("Book an assessment", "احجز تقييمًا")
        rel = b["relatedService"]
        relname = CONTENT[rel.rsplit("/", 1)[1]]["en"]["procedureName"] if rel.rsplit("/", 1)[1] in CONTENT else "Related treatment"
        body = [f'<p class="svc__answer" data-reveal>{e(en["intro"])}</p>',
                article_status(b),
                sections_html(en, ar),
                '<h2>Related pages</h2><div class="device-related__links">' + link_arrow(rel, relname) + link_arrow("/blog", "Blog") + "</div>",
                faq_block(en["faqs"], ar["faqs"]),
                f'<p class="article-note" data-reveal>{note}</p>']
        pair("Related pages", "صفحات ذات صلة")
        main = page_hero([("/blog", "Blog"), (None, en["h1"])], "Article", en["h1"], en["description"], None)
        pair(en["description"], ar["description"])
        main += f'''
    <section class="section" style="padding-top:clamp(2.5rem,5vw,4rem)">
      <div class="container svc">
        <div class="svc__body article">{"".join(body)}</div>
        <aside class="svc__aside">
          <div class="info-card" data-reveal style="text-align:center"><a href="/book" class="btn btn--gold" style="width:100%">Book an assessment</a></div>
        </aside>
      </div>
    </section>'''
        write_page(f"/blog/{b['slug']}", main)


# ---------------------------------------------------------------- edits to existing EN pages
def edit_existing():
    for slug in CONTENT:
        p = ROOT / "services" / f"{slug}.html"
        c = CONTENT[slug]
        if c["kind"] == "service" and p.exists() and "<!--GEN:hero-->" in p.read_text():
            html = p.read_text(encoding="utf-8")
            html = replace_region(html, "hero", hero_html(slug))
            html = replace_region(html, "body", content_body(slug))
            p.write_text(html, encoding="utf-8")
        if c["kind"] == "device":
            p = ROOT / "devices" / slug / "index.html"
            html = p.read_text(encoding="utf-8")
            html = replace_region(html, "hero", hero_html(slug, device=True))
            block = (f'<section class="device-faq device-guide" id="device-faq"><div class="svc__body">'
                     f'{content_body(slug)}</div></section>')
            html = replace_region(html, "device", block)
            p.write_text(html, encoding="utf-8")
    services_page()
    about_page()
    contact_page()
    before_after_page()
    home_reviews()


# ---------------------------------------------------------------- /before-after gallery
BA_TEXT = [("Filter results", "تصفية النتائج"), ("All", "الكل")]


def ba_sessions(n):
    en = "1 session" if n == 1 else f"{n} sessions"
    ar = {1: "جلسة واحدة", 2: "جلستان"}.get(n, f"{n} جلسات" if 3 <= n <= 10 else f"{n} جلسة")
    return pair(en, ar)


def ba_alt(it):
    """The case's own description, led by the treatment when the description does not name it."""
    d = dictionary()
    alt, tr = it["alt"], it["treatment"]
    if tr.lower() in alt.lower():
        return alt
    out = f"{tr}: {alt[0].lower() + alt[1:]}"
    if d.get(tr) and d.get(alt):
        pair(out, f"{d[tr]}: {d[alt]}")
    return out


def ba_caption(it):
    """Label, treatment, then one line with only the details that are filled in the data."""
    meta = []
    if it.get("sessions"):
        meta.append(ba_sessions(int(it["sessions"])))
    if it.get("interval"):
        en = f"{it['interval']} between photos"
        if it.get("interval_ar"):
            pair(en, f"{it['interval_ar']} بين الصورتين")
        meta.append(en)
    if it.get("branch"):
        b = next(x for x in SITE["branches"] if x["id"] == it["branch"])
        meta.append(pair(f"{b.get('name_short_en', b['name_en'])} branch", f"فرع {b['name_ar']}"))
    line = f'<span class="ba__meta">{" · ".join(e(m) for m in meta)}</span>' if meta else ""
    return (f'<figcaption class="ba__cap"><span class="ba__tag">{e(it["label"])}</span>'
            f'<span class="ba__name">{e(it["treatment"])}</span>{line}</figcaption>')


def ba_gallery():
    """/before-after filters and cases from content/before-after.json. A category shows in the
    filter only once a case uses it (so Laser hair removal and Nutrition wait for their first case)."""
    for en_, ar_ in BA_TEXT:
        pair(en_, ar_)
    pair("Laser hair removal", CONTENT["laser-hair-removal"]["ar"]["procedureName"])
    pair("Nutrition", "التغذية")
    items = CASES["items"]
    used = {it["category"] for it in items}
    buttons = ['<button class="filter is-active" data-filter="all" aria-pressed="true">All</button>']
    for c in CASES["categories"]:
        if c["id"] in used:
            buttons.append(f'<button class="filter" data-filter="{c["id"]}" aria-pressed="false">{e(c["label"])}</button>')
    figs = []
    for it in items:
        src = it["image"]
        base, ext = src.rsplit(".", 1)
        w, h = it["width"], it["height"]
        figs.append(f'          <figure class="ba" data-cat="{it["category"]}">\n'
                    f'            <img src="{src}" alt="{e(ba_alt(it))}" loading="lazy" decoding="async" width="{w}" height="{h}" '
                    f'srcset="{base}-320.{ext} 320w, {base}-560.{ext} 560w, {src} {w}w" sizes="(min-width: 981px) 275px, 40vw" />\n'
                    f'            {ba_caption(it)}\n          </figure>')
    filters = ('\n        <div class="filters" data-reveal role="group" aria-label="Filter results">\n          '
               + "\n          ".join(buttons) + "\n        </div>\n")
    grid = '\n        <div class="gallery__grid" id="galleryGrid">\n' + "\n".join(figs) + "\n        </div>\n        "
    return filters, grid


def before_after_page():
    p = ROOT / "before-after.html"
    html = p.read_text(encoding="utf-8")
    if "<!--GEN:ba-filters-->" not in html:
        html = re.sub(r'\n\s*<div class="filters"[^>]*>.*?</div>\n', "<!--GEN:ba-filters--><!--/GEN:ba-filters-->", html, count=1, flags=re.S)
        html = re.sub(r'\n\s*<div class="gallery__grid" id="galleryGrid">.*?</figure>\s*</div>\s*',
                      "<!--GEN:ba-grid--><!--/GEN:ba-grid-->", html, count=1, flags=re.S)
    filters, grid = ba_gallery()
    html = replace_region(html, "ba-filters", filters)
    html = replace_region(html, "ba-grid", grid)
    p.write_text(html, encoding="utf-8")


SVC_TEXT = [
    ("Service categories", "أقسام الخدمات"),
    ("Plastic surgery", "الجراحة التجميلية"),
    ("Nutrition & weight management", "التغذية وإدارة الوزن"),
    ("See skin results", "شاهد نتائج البشرة"),
    ("See dental results", "شاهد نتائج الأسنان"),
    ("Also at Soie: whitening, cosmetic bonding and dental care.", "وفي سواي أيضًا: تبييض الأسنان والترميم التجميلي والعناية بالأسنان."),
    ("About plastic surgery at Soie", "عن الجراحة التجميلية في سواي"),
    ("Not sure what to choose? Our team will help you decide, in New Cairo or Mohandessin.",
     "لا تعرف ماذا تختار؟ سيساعدك فريقنا على اتخاذ القرار، في القاهرة الجديدة أو المهندسين."),
    ("Laser", "الليزر"), ("Botox", "البوتوكس"),
]
SVC_CATS = [
    ("derma", "Derma", "Derma", "Treatments for skin concerns, facial lines and volume.", [
        ("Laser Hair Removal", "/services/laser-hair-removal"), ("Laser", "/services/laser"), ("Botox", "/services/botox"),
        ("Fillers", "/services/dermal-filler"), ("Hydrafacial", "/services/hydrafacial"), ("Medical Facials", "/services/facial"),
        ("Skin Boosters", "/services/skin-boosters"), ("Chemical Peeling", "/services/peeling"), ("Exosomes", "/services/exosomes")]),
    ("nutrition", "Nutrition", "Nutrition", "Practical support with nutrition and weight management.", [
        ("Nutrition & weight management", "/services/nutrition"), ("Body Contouring", "/services/body-contouring"),
        ("Lymphatic Drainage", "/services/lymphatic-drainage"), ("Cellulite Treatment", "/services/cellulite-treatment")]),
    ("dentistry", "Dentistry", "Dentistry", "Cleaning, whitening, veneers and care for your smile.", [
        ("Hollywood Smile", "/services/dentistry"), ("Veneers", "/services/veneers"),
        ("Dental Implants", "/services/dental-implants"), ("Orthodontics", "/services/orthodontics")]),
    ("plastic-surgery", "Plastic Surgery", "Plastic surgery", "Discuss the procedure, recovery and what surgery can achieve.", None),
]
SVC_PLASTIC = ["Rhinoplasty", "Liposuction", "Tummy Tuck", "Facelift", "Breast Augmentation", "Breast Reduction",
               "Gynecomastia", "Brazilian Butt Lift", "Eyelid Surgery", "Fat Transfer"]


def svc_photo(cat):
    """content/services-photos.json: {cat: {base, alt_en, alt_ar, pos}}; images in assets/images/services/<base>-{800,1600}.{avif,webp,jpg}."""
    f = ROOT / "content" / "services-photos.json"
    if not f.exists():
        return ""
    d = json.loads(f.read_text()).get(cat)
    if not d:
        return ""
    pair(d["alt_en"], d["alt_ar"])
    base = f"/assets/images/services/{d['base']}"
    srcs = lambda ext: f"{base}-800.{ext} 800w, {base}-1600.{ext} 1600w"
    sizes = "(max-width: 780px) calc(100vw - 2 * var(--gutter)), 520px"
    pos = f' style="object-position: {d["pos"]}"' if d.get("pos") else ""
    return (f'<figure class="svc-photo" data-s="photo"><picture>'
            f'<source type="image/avif" srcset="{srcs("avif")}" sizes="{sizes}" />'
            f'<source type="image/webp" srcset="{srcs("webp")}" sizes="{sizes}" />'
            f'<img src="{base}-800.jpg" srcset="{srcs("jpg")}" sizes="{sizes}" alt="{e(d["alt_en"])}" width="1600" height="960" loading="lazy" decoding="async"{pos} /></picture>'
            f'<span class="svc-photo__cover" aria-hidden="true"></span></figure>')


def services_page():
    """Services page: category bar, four category sections and one closing band (EN and AR share this)."""
    path = ROOT / "services.html"
    html = path.read_text(encoding="utf-8")
    for en_, ar_ in SVC_TEXT:
        pair(en_, ar_)
    for en_, ar_ in [("Laser Hair Removal", "إزالة الشعر بالليزر"), ("Dental Implants", "زراعة الأسنان"), ("Orthodontics", "تقويم الأسنان")]:
        pair(en_, ar_)
    # hero: h1 in one style, set line by line for the load animation; hero items animate on load (CSS), not on reveal
    html = html.replace('<h1 class="page-hero__title" data-reveal data-reveal-delay="1">Find the right<br /> care <em>for you</em>.</h1>',
                        '<h1 class="page-hero__title svc-h1"><span class="svc-l"><span>Find the right</span></span> '
                        '<span class="svc-l"><span>care <span>for you</span>.</span></span></h1>', 1)
    html = html.replace('<nav class="crumbs" aria-label="Breadcrumb" data-reveal><a href="/">Home</a> <span class="crumbs__sep">·</span> <span>Services</span></nav>',
                        '<nav class="crumbs svc-in svc-in--1" aria-label="Breadcrumb"><a href="/">Home</a> <span class="crumbs__sep">·</span> <span>Services</span></nav>', 1)
    html = html.replace('<p class="eyebrow" data-reveal style="margin-top:1.6rem"><span class="eyebrow__dot"></span> Our treatments</p>',
                        '<p class="eyebrow svc-in svc-in--1" style="margin-top:1.6rem"><span class="eyebrow__dot"></span> Our treatments</p>', 1)
    html = html.replace('<p class="page-hero__lede" data-reveal data-reveal-delay="2">Choose a treatment',
                        '<p class="page-hero__lede svc-in svc-in--3">Choose a treatment', 1)
    if "<!--GEN:services-body-->" not in html:
        a_ = html.index('<section class="section services"')
        b_ = html.index("</main>")
        html = html[:a_] + "<!--GEN:services-body--><!--/GEN:services-body-->\n\n  " + html[b_:]
    bar = "".join(f'<a class="svc-bar__a" href="#{cid}">{e(label)}</a>' for cid, _, label, _, _ in SVC_CATS)
    out = [f'<nav class="svc-bar" aria-label="Service categories"><div class="svc-bar__in">{bar}<span class="svc-bar__line" aria-hidden="true"></span></div></nav>']
    chev = '<span class="sig-chevron" aria-hidden="true"></span>'
    for k, (cid, title, _, summary, rows) in enumerate(SVC_CATS):
        photo = svc_photo(cid)
        head = (f'<div class="svc-cat__head{" has-photo" if photo else ""}"><div class="svc-cat__text">'
                f'<h2 class="svc-cat__title" id="{cid}-title" data-s="rise">{e(title)}</h2>'
                f'<p class="svc-cat__sum" data-s="rise">{e(summary)}</p></div>{photo}</div>')
        if rows:
            body = '<ul class="svc-rows">' + "".join(
                f'<li class="svc-row" data-s="row"><a href="{href}"><span class="svc-row__name">{e(name)}</span>{chev}</a></li>'
                for name, href in rows) + "</ul>"
        else:
            body = ('<ul class="svc-plain">' + "".join(f'<li data-s="item">{e(n)}</li>' for n in SVC_PLASTIC) + "</ul>"
                    '<p class="svc-after" data-s="item"><a class="btn btn--outline" href="/services/plastic-surgery">About plastic surgery at Soie</a></p>')
        if cid == "derma":
            body += '<p class="svc-after" data-s="item"><a class="sig-text-link" href="/before-after">See skin results</a></p>'
        if cid == "dentistry":
            body += ('<p class="svc-also" data-s="item"><a href="/services/dentistry">Also at Soie: whitening, cosmetic bonding and dental care.</a></p>'
                     '<p class="svc-after" data-s="item"><a class="sig-text-link" href="/before-after?cat=dental">See dental results</a></p>')
        out.append(f'<section class="svc-cat{" svc-cat--alt" if k % 2 else ""}" id="{cid}" aria-labelledby="{cid}-title">'
                   f'<div class="svc-cat__wrap">{head}{body}</div></section>')
    out.append('<section class="svc-close"><div class="svc-close__in">'
               '<h2 class="svc-close__title" data-s="rise">Plan your <em>Soie</em> visit.</h2>'
               '<p class="svc-close__sub" data-s="rise">Not sure what to choose? Our team will help you decide, in New Cairo or Mohandessin.</p>'
               '<div class="svc-close__actions"><a class="btn" href="/book" data-s="item">Book your appointment</a>'
               '<button class="btn btn--outline" type="button" data-open-booking data-s="item">Quick WhatsApp booking</button></div>'
               '</div></section>')
    path.write_text(replace_region(html, "services-body", "\n".join(out)), encoding="utf-8")


ABOUT_EXPECT = [
    ("Modern technologies", "We choose the device and products according to the treatment and your assessment."),
    ("Time to understand your needs", "We ask about your goals and medical history before recommending treatment."),
    ("Respect for your features", "We discuss the changes you want and plan treatment around your existing features."),
    ("Personalised plans", "We consider your concerns, your routine and the time you can allow for recovery."),
    ("Attention to safety", "Hygiene, preparation and clear aftercare instructions are part of every visit."),
    ("Room to feel comfortable", "You have time to ask questions and talk through any worries before we begin."),
]
ABOUT_SAFETY = [
    ("A medical assessment and medical history review before treatment", "تقييم طبي ومراجعة للتاريخ الصحي قبل العلاج"),
    ("Hygiene and preparation protocols followed for every procedure", "اتباع بروتوكولات النظافة والتحضير في كل إجراء"),
    ("Options, likely results, side effects and cost explained before you decide", "شرح الخيارات والنتائج المتوقعة والآثار الجانبية والتكلفة قبل اتخاذ القرار"),
    ("Aftercare instructions and follow up after treatment", "تعليمات العناية والمتابعة بعد العلاج"),
]
ABOUT_TEXT = [
    ("Inside Soie", "داخل سواي"),
    ("Specialties in our team", "التخصصات في فريقنا"),
    ("Saturday to Thursday 10:00 AM to 11:00 PM", "من السبت إلى الخميس من 10 صباحًا حتى 11 مساءً"),
    ("Friday 12:00 PM to 10:00 PM", "الجمعة من 12 ظهرًا حتى 10 مساءً"),
    ("A quiet, private setting.", "مكان هادئ يحترم خصوصيتك."),
    ("The lit Soie logo wall at the clinic", "جدار شعار سواي المضاء في العيادة"),
    ("Dental treatment room at Soie Clinics", "غرفة علاج الأسنان في عيادات سواي"),
    ("Our team and standards", "فريقنا ومعاييرنا"),
    ("Safety standards", "معايير السلامة"),
]
AB_TICK = '<svg class="ab-tick" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7" pathLength="1" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def ab_pic(name, alt, w, h, sizes, cls, extra=""):
    srcs = lambda ext: f"/assets/images/bg/{name}-960.{ext} 960w, /assets/images/bg/{name}-1920.{ext} 1920w"
    return (f'<figure class="ab-photo {cls}" data-a="photo"{extra}><picture>'
            f'<source type="image/avif" srcset="{srcs("avif")}" sizes="{sizes}" />'
            f'<source type="image/webp" srcset="{srcs("webp")}" sizes="{sizes}" />'
            f'<img src="/assets/images/bg/{name}-960.jpg" srcset="{srcs("jpg")}" sizes="{sizes}" alt="{e(alt)}" '
            f'width="{w}" height="{h}" loading="lazy" decoding="async" /></picture></figure>')


def about_branch_cards():
    cards = []
    for b in SITE["branches"]:
        name = b.get("name_short_en", b["name_en"])
        addr = f"{b['street_en']}, {b['locality_en']}"
        pair(addr, f"{b['street_ar']}، {b['locality_ar']}")
        maps = b["maps_url"] or "https://www.google.com/maps/search/?api=1&query=" + H.escape(addr.replace(" ", "+")) + "+Egypt"
        phone = "+20 " + b["phone"][3:6] + " " + b["phone"][6:9] + " " + b["phone"][9:]
        cards.append(f'<article class="visit-card ab-card" data-a="rise"><h3>{e(name)}</h3><p>{e(addr)}</p>'
                     '<p class="ab-card__hours">Saturday to Thursday 10:00 AM to 11:00 PM</p>'
                     '<p class="ab-card__hours">Friday 12:00 PM to 10:00 PM</p>'
                     f'<p><a href="tel:{b["phone"]}" dir="ltr">{phone}</a></p><div class="visit-card__actions">'
                     f'<a class="btn" href="https://wa.me/{b["whatsapp"]}" target="_blank" rel="noopener noreferrer">Book on WhatsApp</a>'
                     f'<a class="btn btn--outline" href="{maps}" target="_blank" rel="noopener noreferrer">Open map</a></div></article>')
    return '<div class="visit-cards ab-cards">' + "".join(cards) + "</div>"


VU_TEXT = [
    ("Our branches", "فروعنا"),
    ("Get directions", "احصل على الاتجاهات"),
    ("Call", "اتصال"),
    ("WhatsApp", "واتساب"),
    ("Treatments at this branch", "العلاجات المتاحة في هذا الفرع"),
    ("Today", "اليوم"),
    ("Saturday to Thursday", "من السبت إلى الخميس"),
    ("Friday", "الجمعة"),
    ("10 AM to 11 PM", "من 10 صباحًا حتى 11 مساءً"),
    ("12 PM to 10 PM", "من 12 ظهرًا حتى 10 مساءً"),
    ("Instagram", "إنستجرام"),
    ("Facebook", "فيسبوك"),
]
# which sentence of the branch page's directions text is the short access line
VU_ACCESS = {"new-cairo": 0, "mohandessin": 1}
VU_PIN = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s7-6.2 7-12a7 7 0 10-14 0c0 5.8 7 12 7 12z" fill="none" '
          'stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="10" r="2.4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>')
VU_SOCIAL = [
    ("Instagram", "https://www.instagram.com/soieclinic",
     '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="5" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="12" cy="12" r="3.6" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="17.2" cy="6.8" r="1.1" fill="currentColor"/></svg>'),
    ("Facebook", "https://www.facebook.com/share/1LuwqRbLPB/?mibextid=wwXIfr",
     '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 8h2V5h-2c-2.2 0-3.5 1.3-3.5 3.6V11H8v3h2.5v7h3v-7H16l.5-3h-3V9c0-.7.3-1 1-1z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>'),
]


def branch_maps(b):
    """(search query used by the branch page's 'Open in Google Maps' link, embed query of its map)."""
    addr = f"{b['street_en']}, {b['locality_en']}"
    query = f"{H.escape(addr.replace(' ', '+'))}+Egypt"
    embed_q = (f"{b['lat']},{b['lng']}" if b["lat"] else f"{addr}, Egypt").replace(" ", "+")
    return query, embed_q


def branch_directions(b):
    query, _ = branch_maps(b)
    return b["maps_url"] or f"https://www.google.com/maps/dir/?api=1&amp;destination={query}"


def map_preview(b, extra=""):
    """Non-interactive Google Maps preview (the branch page's embed), loaded by motion.js near the viewport; the whole preview links to directions."""
    short = b.get("name_short_en", b["name_en"])
    _, embed_q = branch_maps(b)
    t_map, t_link = f"Map of the {short} branch", f"Get directions to the {short} branch on Google Maps"
    pair(t_map, f"خريطة فرع {b['name_ar']}")
    pair(t_link, f"احصل على الاتجاهات إلى فرع {b['name_ar']} على خرائط جوجل")
    src = f"https://www.google.com/maps?q={embed_q}&amp;output=embed"
    return (f'<a class="vu-map" href="{branch_directions(b)}" target="_blank" rel="noopener noreferrer" aria-label="{e(t_link)}"{extra}>'
            f'<iframe title="{e(t_map)}" data-src="{src}" tabindex="-1" referrerpolicy="no-referrer-when-downgrade"></iframe>'
            f'<span class="vu-map__cover" aria-hidden="true"></span>'
            f'<span class="vu-chip" aria-hidden="true">{VU_PIN}<span>{e(short)}</span></span></a>')


def vu_sentences(text):
    return [s if s.endswith(".") else s + "." for s in re.split(r"(?<=\.)\s+", text.strip()) if s]


def contact_branch_card(b, k):
    name = b["name_en"]
    short = b.get("name_short_en", name)
    query, embed_q = branch_maps(b)
    dest = branch_directions(b)
    i = VU_ACCESS.get(b["id"], 0)
    access_en, access_ar = vu_sentences(b["directions_en"])[i], vu_sentences(b["directions_ar"])[i]
    pair(access_en, access_ar)
    pair(b["street_en"], b["street_ar"]); pair(b["locality_en"], b["locality_ar"]); pair(name, b["name_ar"])
    lab = {
        "map": (f"Map of the {short} branch", f"خريطة فرع {b['name_ar']}"),
        "maplink": (f"Get directions to the {short} branch on Google Maps", f"احصل على الاتجاهات إلى فرع {b['name_ar']} على خرائط جوجل"),
        "dir": (f"Get directions to the {short} branch", f"احصل على الاتجاهات إلى فرع {b['name_ar']}"),
        "wa": (f"WhatsApp the {short} branch", f"راسل فرع {b['name_ar']} على واتساب"),
        "call": (f"Call the {short} branch", f"اتصل بفرع {b['name_ar']}"),
        "tr": (f"Treatments at the {short} branch", f"العلاجات المتاحة في فرع {b['name_ar']}"),
    }
    for en_, ar_ in lab.values():
        pair(en_, ar_)
    L = {k_: e(v[0]) for k_, v in lab.items()}
    return f'''<article class="vu-card" data-v="card" aria-labelledby="vu-b{k}">
{map_preview(b, " data-ci")}
<h3 class="vu-card__name" id="vu-b{k}" data-ci>{e(name)}</h3>
<p class="vu-card__addr" data-ci><span>{e(b["street_en"])}</span> <span>{e(b["locality_en"])}</span></p>
<p class="vu-card__access" data-ci>{e(access_en)}</p>
<a class="btn vu-card__dir" href="{dest}" target="_blank" rel="noopener noreferrer" aria-label="{L["dir"]}" data-ci>Get directions</a>
<div class="vu-card__pair" data-ci><a class="btn btn--outline" href="https://wa.me/{b["whatsapp"]}" target="_blank" rel="noopener noreferrer" aria-label="{L["wa"]}">WhatsApp</a>
<a class="btn btn--outline" href="tel:{b["phone"]}" aria-label="{L["call"]}">Call</a></div>
<p class="vu-card__more" data-ci><a class="sig-text-link" href="/branches/{b["id"]}" aria-label="{L["tr"]}">Treatments at this branch</a></p>
</article>'''


def contact_page():
    """Visit us page: hero (status pill, photo cover), branch cards, two-row hours, follow rows, closing band."""
    path = ROOT / "contact.html"
    html = path.read_text(encoding="utf-8")
    for en_, ar_ in VU_TEXT:
        pair(en_, ar_)
    # ---- hero text
    if "<!--GEN:contact-hero-->" not in html:
        a_ = html.index('<nav class="crumbs"', html.index('<section class="page-hero'))
        b_ = html.index("</div>", html.index('class="page-hero__lede"'))
        html = html[:a_] + "<!--GEN:contact-hero--><!--/GEN:contact-hero-->\n      " + html[b_:]
    hero = ('<nav class="crumbs svc-in svc-in--1" aria-label="Breadcrumb"><a href="/">Home</a> <span class="crumbs__sep">·</span> <span>Contact</span></nav>'
            '<h1 class="page-hero__title vu-h1"><span class="svc-l"><span>Visit</span></span> '
            '<span class="svc-l"><span>us at <em>Soie</em>.</span></span></h1>'
            '<p class="page-hero__lede svc-in svc-in--3">Find us in New Cairo and Mohandessin (Mohandseen), seven days a week. '
            'Message your preferred branch for directions or help with booking.</p>'
            f'<div class="vu-pill svc-in vu-in--4" id="openStatus" aria-live="polite" data-detail data-schedule="{about_schedule()}">'
            '<span class="vu-pill__dot" aria-hidden="true"></span><span id="openStatusText" data-i18n-live>Open 7 days a week</span></div>')
    html = replace_region(html, "contact-hero", hero)
    if 'class="vu-cover"' not in html:
        html = html.replace('decoding="async" fetchpriority="high" />\n        </picture>',
                            'decoding="async" fetchpriority="high" />\n        </picture><span class="vu-cover" aria-hidden="true"></span>', 1)
    # ---- body
    if "<!--GEN:contact-body-->" not in html:
        a_ = html.index('<section class="section contact"')
        b_ = html.index('<section class="section cta-band">')
        html = html[:a_] + "<!--GEN:contact-body--><!--/GEN:contact-body-->\n\n    " + html[b_:]
    cards = "\n".join(contact_branch_card(b, k + 1) for k, b in enumerate(SITE["branches"]))
    rows = [("6,0,1,2,3,4", "Saturday to Thursday", "10 AM to 11 PM"), ("5", "Friday", "12 PM to 10 PM")]
    hrows = "".join(
        f'<li class="vu-hrow" data-v="row" data-days="{d}"><span class="vu-hl" aria-hidden="true"></span>'
        f'<span class="vu-hrow__day"><span class="vu-t">{e(day)}</span><span class="vu-today">Today</span></span>'
        f'<span class="vu-hrow__time vu-t">{e(tm)}</span></li>' for d, day, tm in rows)
    social = "".join(
        f'<li class="vu-frow" data-v="row"><a href="{href}" target="_blank" rel="noopener noreferrer">'
        f'<span class="vu-frow__name vu-t">{ico}<span>{name}</span></span><span class="sig-chevron vu-t" aria-hidden="true"></span></a></li>'
        for name, href, ico in VU_SOCIAL)
    body = f'''<section class="vu-branches" aria-labelledby="vu-branches-title"><div class="vu-wrap">
<h2 class="vu-h2" id="vu-branches-title" data-v="rise">Our branches</h2>
<div class="vu-cards">
{cards}
</div></div></section>

<section class="vu-hours" id="hours" aria-labelledby="vu-hours-title"><div class="vu-wrap vu-hours__grid">
<div class="vu-hours__intro">
<h2 class="vu-h2" id="vu-hours-title" data-v="rise">We're here<br />when you need us.</h2>
<p class="vu-hours__note" data-v="rise">Both branches are open every day. You can visit without an appointment, but booking ahead helps us arrange a time that suits you.</p>
</div>
<div class="vu-hours__side"><ul class="vu-hrows">{hrows}</ul>
<p class="vu-hours__cta" data-v="rise"><a class="btn" href="/book">Reserve your slot</a></p></div>
</div></section>

<section class="vu-follow" aria-labelledby="vu-follow-title"><div class="vu-wrap">
<h2 class="vu-h2 vu-follow__title" id="vu-follow-title" data-v="rise">Follow Soie Clinics</h2>
<ul class="vu-frows">{social}</ul>
</div></section>'''
    html = replace_region(html, "contact-body", body)
    # closing band: same wording, on the still silk image
    html = html.replace('<section class="section cta-band">', '<section class="section cta-band vu-close">', 1)
    html = re.sub(r'(<section class="section cta-band vu-close">.*?</section>)',
                  lambda m: m.group(1).replace(" data-reveal>", ' data-v="rise">'), html, count=1, flags=re.S)
    path.write_text(html, encoding="utf-8")


def about_schedule():
    """'0,1,2=10:00 AM to 11:00 PM;5=...' from site-data.json hours.spec, read by script.js initHours."""
    days = {"Sunday": 0, "Monday": 1, "Tuesday": 2, "Wednesday": 3, "Thursday": 4, "Friday": 5, "Saturday": 6}
    def ampm(t):
        h, m = map(int, t.split(":"))
        return f"{(h % 12) or 12}:{m:02d} {'PM' if h >= 12 else 'AM'}"
    return ";".join(",".join(str(days[d]) for d in sp["days"]) + "=" + ampm(sp["opens"]) + " to " + ampm(sp["closes"])
                    for sp in SITE["hours"]["spec"])


def about_page():
    """About page body (sections 2 to 6). Wording comes from the previous page; EN and AR share this template."""
    path = ROOT / "about.html"
    html = path.read_text(encoding="utf-8")
    for en_, ar_ in ABOUT_TEXT + ABOUT_SAFETY:
        pair(en_, ar_)
    for t_ in BRAND["team_specialties"]:
        pair(t_["en"], t_["ar"])
    if "<!--GEN:about-body-->" not in html:
        a = html.index('<section class="section about"')
        b = html.index("</main>")
        html = html[:a] + "<!--GEN:about-body--><!--/GEN:about-body-->\n\n" + html[b:]
    stats = [("2", "02", "2", "", "Cairo branches"), (str(len(BRAND["team_specialties"])), f'{len(BRAND["team_specialties"]):02d}', "2", "", "Specialties in our team"),
             ("10", "10+", "", "+", "Treatment options"), ("7", "7", "", "", "Days a week")]
    stat_html = "".join(
        f'<div class="ab-stat" data-a="rise"><span class="ab-stat__num" data-to="{to}"{f" data-pad={chr(34)}{pad}{chr(34)}" if pad else ""}'
        f'{f" data-suffix={chr(34)}{suf}{chr(34)}" if suf else ""}>{shown}</span><span class="ab-stat__label">{lab}</span></div>'
        for to, shown, pad, suf, lab in stats)
    rows = "".join(
        f'<li class="ab-row" data-a="rise"><span class="ab-line" data-a="line" aria-hidden="true"></span>'
        f'<span class="ab-row__num" aria-hidden="true">{k + 1:02d}</span><div><h3 class="ab-row__title">{e(t_)}</h3>'
        f'<p class="ab-row__desc">{e(d_)}</p></div></li>' for k, (t_, d_) in enumerate(ABOUT_EXPECT))
    tiles = "".join(
        f'<li class="ab-tile" data-a="rise"><span class="ab-tile__num" aria-hidden="true">{k + 1:02d}</span>'
        f'<span class="ab-tile__name">{e(t_["en"])}</span></li>' for k, t_ in enumerate(BRAND["team_specialties"]))
    checks = "".join(
        f'<li class="ab-check" data-a="rise">{AB_TICK}<span>{e(en_)}</span><span class="ab-line" data-a="line" aria-hidden="true"></span></li>'
        for en_, _ in ABOUT_SAFETY)
    facts = ""
    if BRAND["founding_year"]:
        pair(f"Founded in {BRAND['founding_year']}", f"تأسست في {BRAND['founding_year']}")
        facts += f'<p class="ab-fact" data-a="rise">Founded in {BRAND["founding_year"]}</p>'
    if BRAND["licence_number"]:
        facts += f'<p class="ab-fact" data-a="rise">Licence {e(BRAND["licence_number"])}</p>'
    body = f"""<section class="ab-who" aria-labelledby="ab-who-title"><div class="ab-wrap">
<div class="ab-who__grid"><div class="ab-who__text">
<p class="ab-eyebrow" data-a="rise">Who we are</p>
<h2 class="ab-h2" id="ab-who-title" data-a="words">Care that starts<br /> with <em>listening</em>.</h2>
<p class="ab-lede" data-a="rise">You may have a specific concern, or simply want to know where to start. We listen, assess your needs and explain what treatment could offer you.</p>
<p class="ab-body" data-a="rise">At Soie Clinics, you can ask questions, compare your options and take time to decide. Your plan includes what to expect during treatment, how to care for the area afterwards and when to come back for a review.</p>
</div>{ab_pic("contact", "The lit Soie logo wall at the clinic", 960, 600, "(max-width: 780px) 100vw, 50vw", "ab-photo--wall")}</div>
<div class="ab-stats">{stat_html}</div>
</div></section>

<section class="ab-expect" aria-labelledby="ab-expect-title"><div class="ab-wrap"><div class="ab-panel">
<p class="ab-eyebrow" data-a="rise">Why choose us</p>
<h2 class="ab-h2" id="ab-expect-title" data-a="words">What you can expect at Soie</h2>
<ol class="ab-rows">{rows}</ol>
</div></div></section>

<section class="ab-inside" aria-labelledby="ab-inside-title"><div class="ab-wrap">
<p class="ab-eyebrow" data-a="rise">Inside Soie</p>
<h2 class="ab-h2" id="ab-inside-title" data-a="words">A quiet, private setting.</h2>
<div class="ab-collage">{ab_pic("visit", "Corridor leading to the treatment rooms at Soie Clinics", 960, 600, "(max-width: 780px) 56vw, 640px", "ab-collage__a", ' data-par="0.07"')}{ab_pic("dentistry", "Dental treatment room at Soie Clinics", 960, 540, "(max-width: 780px) 41vw, 480px", "ab-collage__b", ' data-par="-0.06"')}</div>
</div></section>

<!--GEN:trust--><!--/GEN:trust-->

<section class="ab-hours" id="hours" aria-labelledby="ab-hours-title"><div class="ab-wrap">
<p class="ab-eyebrow" data-a="rise">Opening hours</p>
<h2 class="ab-h2" id="ab-hours-title" data-a="words">We're here<br />when you need us.</h2>
<p class="ab-body hours__note" data-a="rise">Both branches are open every day. You can visit without an appointment, but booking ahead helps us arrange a time that suits you.</p>
<div class="hours__status" id="openStatus" aria-live="polite" data-schedule="{about_schedule()}" data-a="rise"><span class="hours__dot"></span><span id="openStatusText" data-i18n-live>Open 7 days a week</span></div>
<p class="ab-reserve" data-a="rise"><a class="btn btn--gold" href="/book">Reserve your slot</a></p>
{about_branch_cards()}
</div></section>
"""
    trust = f"""<section class="ab-standards" id="standards" aria-labelledby="ab-std-title"><div class="ab-wrap">
<p class="ab-eyebrow" data-a="rise">Our team and standards</p>
<h2 class="ab-h2" id="ab-std-title" data-a="words">Specialties in our team</h2>{facts}
<ul class="ab-tiles">{tiles}</ul>
<h3 class="ab-h3" data-a="rise">Safety standards</h3>
<ul class="ab-checks">{checks}</ul>
{reviewed_line(META["/about"]["last_reviewed"])}
</div></section>"""
    html = replace_region(html, "about-body", body.replace("<!--GEN:trust--><!--/GEN:trust-->", "<!--GEN:trust-->" + trust + "<!--/GEN:trust-->"))
    path.write_text(html, encoding="utf-8")


def about_trust():
    p = ROOT / "about.html"
    html = p.read_text(encoding="utf-8")
    if "<!--GEN:trust-->" not in html:
        html = html.replace('<section class="section cta-band">',
                            '<!--GEN:trust--><!--/GEN:trust-->\n    <section class="section cta-band">', 1)
    items = []
    pair("Our team and standards", "فريقنا ومعاييرنا")
    pair("Specialties in our team", "التخصصات في فريقنا")
    pair("Safety standards", "معايير السلامة")
    if BRAND["founding_year"]:
        pair(f"Founded in {BRAND['founding_year']}", f"تأسست في {BRAND['founding_year']}")
        items.append(f"<p data-reveal>Founded in {BRAND['founding_year']}</p>")
    if BRAND["licence_number"]:
        items.append(f'<p data-reveal>Licence {e(BRAND["licence_number"])}</p>')
    for t in BRAND["team_specialties"]:
        pair(t["en"], t["ar"])
    safety = [
        ("A medical assessment and medical history review before treatment", "تقييم طبي ومراجعة للتاريخ الصحي قبل العلاج"),
        ("Hygiene and preparation protocols followed for every procedure", "اتباع بروتوكولات النظافة والتحضير في كل إجراء"),
        ("Options, likely results, side effects and cost explained before you decide", "شرح الخيارات والنتائج المتوقعة والآثار الجانبية والتكلفة قبل اتخاذ القرار"),
        ("Aftercare instructions and follow up after treatment", "تعليمات العناية والمتابعة بعد العلاج"),
    ]
    for en_, ar_ in safety:
        pair(en_, ar_)
    block = f'''<section class="section" id="standards">
      <div class="container svc"><div class="svc__body">
        <h2>Our team and standards</h2>
        {"".join(items)}
        <h3>Specialties in our team</h3>
        {tick_list([t["en"] for t in BRAND["team_specialties"]])}
        <h3>Safety standards</h3>
        {tick_list([s[0] for s in safety])}
        {reviewed_line(META["/about"]["last_reviewed"])}
      </div></div>
    </section>'''
    p.write_text(replace_region(html, "trust", block), encoding="utf-8")


RV_TEXT = [
    ("Read more", "اقرأ المزيد"), ("Show less", "عرض أقل"),
    ("Read all reviews on Google", "اقرأ كل التقييمات على جوجل"),
    ("Previous review", "التقييم السابق"), ("Next review", "التقييم التالي"),
    ("Pause reviews", "إيقاف التقييمات مؤقتًا"), ("Play reviews", "تشغيل التقييمات"),
    ("Client reviews", "تقييمات العملاء"), ("Google review", "تقييم على جوجل"),
    ("5 out of 5 stars", "خمس نجوم من خمس"),
]
RV_STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.6l2.8 6.1 6.6.7-4.9 4.5 1.4 6.5L12 17.1l-5.9 3.3 1.4-6.5-4.9-4.5 6.6-.7z" fill="currentColor"/></svg>'
RV_ARROW = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>'
RV_MAPS = "https://maps.app.goo.gl/N7cUNHKMz3ZwnkaB7"


def reviews_order(lang):
    """Page language first, shorter before longer. Reviews naming a doctor are never shown."""
    return sorted(displayed_reviews(), key=lambda r: (r["lang"] != lang, len(r["text"])))


def reviews_block(lang):
    """Homepage 'Real client reviews': one review at a time (motion.js reviews). Data: content/reviews.json."""
    for en_, ar_ in RV_TEXT:
        pair(en_, ar_)
    items = []
    for i, r in enumerate(reviews_order(lang)):
        rtl_ = r["lang"] == "ar"
        stars = ""
        if r.get("rating"):
            n = int(r["rating"])
            stars = (f'<p class="rv-item__stars" role="img" aria-label="{n} out of 5 stars">'
                     + "".join(f'<span style="--si:{k}">{RV_STAR}</span>' for k in range(n)) + "</p>")
        src = '<p class="rv-item__src">Google review</p>' if r.get("source") == "Google" else ""
        items.append(
            f'<article class="rv-item{" is-active" if i == 0 else ""}" dir="{"rtl" if rtl_ else "ltr"}" data-lang="{r["lang"]}">'
            f'{stars}<blockquote class="rv-item__quote" lang="{r["lang"]}" data-i18n-ignore><p>{e(r["text"])}</p></blockquote>'
            f'<button class="rv-item__more" type="button" aria-expanded="false">Read more</button>{src}</article>')
    return (
        '<div class="rv2">'
        '<div class="rv2__stage" tabindex="0" role="group" aria-roledescription="carousel" aria-label="Client reviews">' + "".join(items) + '</div>'
        '<div class="rv2__ctrl"><div class="rv2__meter"><span class="rv2__bar" aria-hidden="true"><span></span></span>'
        '</div>'
        '<div class="rv2__btns">'
        f'<button class="rv2__btn rv2__prev" type="button" aria-label="Previous review">{RV_ARROW}</button>'
        f'<button class="rv2__btn rv2__next" type="button" aria-label="Next review">{RV_ARROW}</button></div></div>'
        '<p class="rv2__live" aria-live="polite"></p>'
        f'<p class="rv2__more-link"><a href="{RV_MAPS}" target="_blank" rel="noopener noreferrer">Read all reviews on Google</a></p>'
        '</div>')


def home_reviews():
    p = ROOT / "index.html"
    html = p.read_text(encoding="utf-8")
    reviews = displayed_reviews()
    pair("Google review", "تقييم على جوجل")
    pair("WhatsApp message", "رسالة على واتساب")
    pair("View screenshot", "عرض لقطة الشاشة")
    pair("5 out of 5 stars", "خمس نجوم من خمس")
    pair("Pause reviews", "إيقاف التقييمات مؤقتًا")
    pair("Play reviews", "تشغيل التقييمات")
    pair("Close", BASE_DICT.get("Close", "إغلاق"))
    dates = {"a year ago": "منذ عام", "11 months ago": "منذ 11 شهرًا", "5 months ago": "منذ 5 أشهر",
             "3 months ago": "منذ 3 أشهر", "2 months ago": "منذ شهرين", "a month ago": "منذ شهر", "3 weeks ago": "منذ 3 أسابيع"}
    for k, v in dates.items():
        pair(k, v)
    old = dict(re.findall(r'data-shot="(/assets/images/reviews/[^"]+)" data-alt="([^"]*)"', html))
    old.update(dict(re.findall(r'<img src="(/assets/images/reviews/[^"]+)" alt="([^"]*)"', html)))
    cards = []
    for r in reviews:
        if not r["text"] or r["source"] != "Google":
            continue
        src = "/" + r["image"].lstrip("/")
        alt = old.get(src, "Client review of Soie Clinics")
        label = "Google review" if r["source"] == "Google" else "WhatsApp message"
        paras = "".join(f"<p>{e(x)}</p>" for x in [r["text"]])
        cards.append(f'<article class="rv-card"><blockquote lang="{r["lang"]}" data-i18n-ignore>{paras}</blockquote></article>')
    if "<!--GEN:rv-block-->" not in html:
        html = re.sub(r'<div class="rv" data-reveal>.*?(</section>)', r'<!--GEN:rv-block--><!--/GEN:rv-block-->\n    \1', html, count=1, flags=re.S)
        html = re.sub(r'\s*<p class="eyebrow" data-reveal><span class="eyebrow__dot"></span> From our clients</p>', "", html, count=1)
        html = html.replace('<h2 class="section__title section__title--center" data-reveal>Real client reviews</h2>',
                            '<h2 class="section__title section__title--center rv2__title">Real client reviews</h2>', 1)
        html = html.replace('<p class="section__sub" data-reveal>What our clients say about their visits to Soie Clinics.</p>',
                            '<p class="section__sub rv2__sub">What our clients say about their visits to Soie Clinics.</p>', 1)
    html = replace_region(html, "rv-block", reviews_block("en"))
    pair("Client reviews, scroll horizontally", "تقييمات العملاء، مرّر أفقيًا")
    pair("Messages from clients about their visits to Soie Clinics. Tap a review to see the original screenshot.",
         "رسائل من عملائنا عن زياراتهم لعيادات سواي. اضغط على التقييم لعرض لقطة الشاشة الأصلية.")
    for old_sub in ("Messages from clients about their visits to Soie Clinics. Tap a review to read it in full.",
                    "Messages from clients about their visits to Soie Clinics. Tap a review to see the original screenshot."):
        html = html.replace(old_sub, "What our clients say about their visits to Soie Clinics.")
    pair("What our clients say about their visits to Soie Clinics.", "ما يقوله عملاؤنا عن زياراتهم لعيادات سواي.")
    p.write_text(html, encoding="utf-8")
    home_marquee_and_care()


CARE_ROWS = [
    ("/services", "Skin & injectables", "Facials, skin boosters, Botox and fillers",
     [("Botox", "البوتوكس", "botox"), ("Fillers", "الفيلر", "dermal-filler"), ("Hydrafacial", "هيدرافيشيال", "hydrafacial"),
      ("Skin boosters", "سكن بوستر", "skin-boosters"), ("Peeling", "التقشير", "peeling")]),
    ("/services/laser", "Laser & body", "Hair reduction, skin texture and body care",
     [("Laser hair removal", "إزالة الشعر بالليزر", "laser-hair-removal"), ("Skin laser", "ليزر البشرة", "laser"),
      ("Body contouring", "نحت الجسم", "body-contouring"), ("Cellulite", "السيلوليت", "cellulite-treatment")]),
    ("/services/dentistry", "Dental care", "Whitening, veneers and smile design",
     [("Veneers", "الفينير", "veneers"), ("Whitening", "التبييض", "dentistry"),
      ("Implants", "زراعة الأسنان", "dental-implants"), ("Orthodontics", "تقويم الأسنان", "orthodontics")]),
]
CARE_THREAD = ('<svg class="care-thread" viewBox="0 0 86 9" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
               '<path d="M0 5 C 14 1.5, 26 8, 43 4.6 S 72 1.8, 86 5" fill="none" stroke="currentColor" stroke-width="1.1" '
               'stroke-linecap="round" pathLength="1" vector-effect="non-scaling-stroke"/></svg>')


def care_section():
    rows = []
    for href, title, sub, chips in CARE_ROWS:
        for en_, ar_, _ in chips:
            pair(en_, ar_)
        lis = "".join(f'<li><a class="care-chip" href="/services/{slug}">{e(en_)}</a></li>' for en_, _, slug in chips)
        rows.append(
            f'<div class="sig-service care-row">'
            f'<span class="care-sheen" aria-hidden="true"><i></i></span>'
            f'<a class="care-row__link" href="{href}"><span class="sig-service-title">{e(title)}</span>'
            f'<span class="sig-service-sub">{e(sub)}</span></a>'
            f'<span class="care-chev" aria-hidden="true"><span class="sig-chevron"></span></span>'
            f'<div class="care-chips"><ul>{lis}</ul></div>'
            f'<span class="care-rowline" aria-hidden="true"></span><span class="care-progress" aria-hidden="true"></span></div>')
    return ('<span class="care-rule" aria-hidden="true"></span>'
            '<div class="care-intro"><h2 class="sig-section-title care-title" id="care-title">Find the care you need.</h2>'
            '<p class="sig-section-copy care-copy">Start with what you would like to improve. We can help you understand the '
            'options and decide where to begin.</p>'
            f'<a class="care-all" href="/services"><span>All treatments</span>{CARE_THREAD}</a></div>'
            '<div class="sig-services-list care-list"><span class="care-list-rule" aria-hidden="true"></span>'
            + "".join(rows) + "</div>")


RESULTS_TEXT = [
    ("See the results.", "شاهد النتائج."),
    ("A few results from our clients. Tap one to see more like it.", "بعض نتائج عملائنا. اضغط على أي نتيجة لتشاهد المزيد من النوع نفسه."),
    ("See all results", "شاهد كل النتائج"),
    ("Results vary from person to person.", "تختلف النتائج من شخص لآخر."),
    ("Client results, scroll horizontally", "نتائج العملاء، مرّر أفقيًا"),
    ("Pause results", "إيقاف النتائج مؤقتًا"),
    ("Play results", "تشغيل النتائج"),
]


def results_cards():
    """Homepage 'See the results.': one data file (content/results.json) drives the cards and their images."""
    from PIL import Image
    data = json.loads((ROOT / "content" / "results.json").read_text())["cards"]
    gallery = (ROOT / "before-after.html").read_text(encoding="utf-8")
    alts = dict(re.findall(r'<img src="(/assets/images/ba-[^"]+)" alt="([^"]*)"', gallery))
    for en_, ar_ in RESULTS_TEXT:
        pair(en_, ar_)
    out_dir = ROOT / "assets" / "images" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    cards = []
    for c in data:
        src = ROOT / c["image"].lstrip("/")
        name = Path(c["image"]).stem
        jpg, webp = out_dir / f"{name}.jpg", out_dir / f"{name}.webp"
        im = Image.open(src).convert("RGB")
        W, H = im.size
        x0, y0, x1, y1 = c.get("crop") or [0, 0, 1, 1]
        im = im.crop((round(x0 * W), round(y0 * H), round(x1 * W), round(y1 * H)))
        w, h = im.size
        r = max(560 / w, 700 / h)
        im = im.resize((round(w * r), round(h * r)), Image.LANCZOS)
        left, top = (im.width - 560) // 2, (im.height - 700) // 2
        im = im.crop((left, top, left + 560, top + 700))
        im.save(jpg, quality=84, optimize=True, progressive=True)
        im.save(webp, quality=80)
        alt = alts.get(c["image"], c["caption"] + " before and after at Soie Clinics")
        rel = f"/assets/images/results/{name}"
        cards.append(
            f'<a class="result-card" href="/before-after?cat={c["category"]}" data-before="{c["before"]}">'
            f'<span class="result-card__photo"><picture><source type="image/webp" srcset="{rel}.webp" />'
            f'<img src="{rel}.jpg" alt="{e(alt)}" width="560" height="700" loading="lazy" decoding="async" /></picture>'
            f'<span class="result-card__cover" aria-hidden="true"></span></span>'
            f'<span class="result-card__cap"><span>{e(c["caption"])}</span><span class="sig-chevron" aria-hidden="true"></span></span></a>')
    return (
        '<div class="results__head"><h2 class="sig-section-title results__title" id="results-title">See the results.</h2>'
        '<p class="sig-section-copy results__lead">A few results from our clients. Tap one to see more like it.</p></div>'
        '<div class="results__row" tabindex="0" aria-label="Client results, scroll horizontally">' + "".join(cards) + '</div>'
        '<div class="results__progress"><div class="results__segs" aria-hidden="true"></div>''</div>'
        '<div class="results__actions"><a class="btn" href="/before-after">See all results</a>'
        '<a class="btn btn--outline" href="/book" data-open-booking>Book appointment</a></div>'
        '<p class="results__note">Results vary from person to person.</p>')


VISIT_PHOTO = ("contact", 960, 600,
               "The lit Soie logo wall above the reception desk at Soie Clinics",
               "جدار شعار سواي المضاء فوق مكتب الاستقبال في عيادات سواي")


def visit_photo():
    """Home #visit photo: the lit logo wall at reception (assets/images/bg/contact-*), avif/webp/jpg."""
    name, w, h, alt, alt_ar = VISIT_PHOTO
    pair(alt, alt_ar)
    sizes = "(max-width: 780px) calc(100vw - 42px), 1200px"
    srcs = lambda ext: f"/assets/images/bg/{name}-960.{ext} 960w, /assets/images/bg/{name}-1920.{ext} 1920w"
    return (f'<div class="sig-visit-photo" data-reveal><picture>'
            f'<source type="image/avif" srcset="{srcs("avif")}" sizes="{sizes}" />'
            f'<source type="image/webp" srcset="{srcs("webp")}" sizes="{sizes}" />'
            f'<img src="/assets/images/bg/{name}-960.jpg" srcset="{srcs("jpg")}" sizes="{sizes}" alt="{e(alt)}" '
            f'width="{w}" height="{h}" loading="lazy" decoding="async" /></picture></div>')


def visit_branches():
    cards = []
    for b in SITE["branches"]:
        name = b.get("name_short_en", b["name_en"])
        addr = f"{b['street_en']}, {b['locality_en']}"
        maps = branch_directions(b)
        phone = "+20 " + b["phone"][3:6] + " " + b["phone"][6:9] + " " + b["phone"][9:]
        cards.append(f'<article class="visit-card" data-reveal>{map_preview(b)}<h3>{e(name)}</h3><p>{e(b["street_en"])}</p>'
                     f'<p><a href="tel:{b["phone"]}" dir="ltr">{phone}</a></p><div class="visit-card__actions">'
                     f'<a class="btn" href="https://wa.me/{b["whatsapp"]}" target="_blank" rel="noopener noreferrer">Book on WhatsApp</a>'
                     f'<a class="btn btn--outline" href="{maps}" target="_blank" rel="noopener noreferrer">Open map</a></div></article>')
    return '<div class="visit-cards">' + "".join(cards) + "</div>"


def home_marquee_and_care():
    p = ROOT / "index.html"
    html = p.read_text(encoding="utf-8")
    pair("Treatments", BASE_DICT.get("Treatments", "العلاجات"))
    services = [s for s, c in CONTENT.items() if c["kind"] == "service"]
    half = (len(services) + 1) // 2
    rows = []
    for chunk in (services[:half], services[half:]):
        lis = "".join(f'<li><a href="/services/{s}">{e(service_name(s))}</a></li>' for s in chunk)
        rows.append(f'<div class="m-row"><ul class="m-track">{lis}</ul></div>')
    strip = '<nav class="m-marquee" aria-label="Treatments">' + "".join(rows) + "</nav>"
    if "<!--GEN:marquee-->" not in html:
        html = re.sub(r'(<div class="sig-hero-foot[^"]*">.*?</div>)', r'\1\n<!--GEN:marquee--><!--/GEN:marquee-->', html, count=1, flags=re.S)
    html = replace_region(html, "marquee", strip)
    # results section between the devices and the reviews
    if "<!--GEN:results-->" not in html:
        html = html.replace('<section class="section testimonials sig-reviews" id="testimonials">',
                            '<section class="results" id="results" aria-labelledby="results-title"><!--GEN:results--><!--/GEN:results--></section>\n'
                            '<section class="section testimonials sig-reviews" id="testimonials">', 1)
    html = replace_region(html, "results", results_cards())
    # the care section is generated so EN and AR share one template (rows, chips, thread)
    if "<!--GEN:care-->" not in html:
        html = re.sub(r'(<section class="sig-care[^"]*" id="care" aria-labelledby="care-title">).*?(</section>)',
                      r'\1<!--GEN:care--><!--/GEN:care-->\2', html, count=1, flags=re.S)
        html = html.replace('class="sig-care sig-wrap sig-rule"', 'class="sig-care sig-wrap"', 1)
    html = replace_region(html, "care", care_section())
    # the care section has no image (redesign brief 4.3)
    html = re.sub(r"<!--GEN:care-media-->.*?<!--/GEN:care-media-->", "", html, flags=re.S)
    if "<!--GEN:visit-photo-->" not in html:
        html = re.sub(r'<div class="sig-visit-photo" data-reveal>.*?</div>', "<!--GEN:visit-photo--><!--/GEN:visit-photo-->",
                      html, count=1, flags=re.S)
    html = replace_region(html, "visit-photo", visit_photo())
    html = replace_region(html, "visit-branches", visit_branches())
    reviews = [r for r in json.loads((ROOT / "content" / "reviews.json").read_text()) if r["text"] and r["source"] == "Google"]
    pair(f"of {len(reviews)}", f"من {len(reviews)}")
    html = re.sub(r"<!--GEN:rv-count-->.*?<!--/GEN:rv-count-->", "", html, flags=re.S)
    for en_, ar_ in [("Skin, laser, body and dental care in New Cairo and Mohandessin.",
                      "عناية بالبشرة والليزر والجسم والأسنان في القاهرة الجديدة والمهندسين."),
                     ("UMC 216, Fifth Settlement", "عيادة 216، التجمع الخامس"), ("Mohandessin", "المهندسين"),
                     ("Book on WhatsApp", "احجز عبر واتساب"), ("Open map", "افتح الخريطة")]:
        pair(en_, ar_)
    p.write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- page list
def all_pages():
    pages = {}
    for url, m in META.items():
        pages[url] = {"type": "page"}
    for slug, c in CONTENT.items():
        pages[f"/services/{slug}" if c["kind"] == "service" else f"/devices/{slug}"] = {"type": c["kind"], "slug": slug}
    for b in SITE["branches"]:
        pages[f"/branches/{b['id']}"] = {"type": "branch", "branch": b}
    pages["/blog"] = {"type": "blog-index"}
    for slug in BLOG:
        pages[f"/blog/{slug}"] = {"type": "article", "slug": slug}
    return pages


def page_meta(url, info):
    t = info["type"]
    if t in ("service", "device"):
        c = CONTENT[info["slug"]]
        return {l: {"title": c[l]["title"], "description": c[l]["description"]} for l in ("en", "ar")}
    if t == "article":
        b = BLOG[info["slug"]]
        out = {}
        for l, brand in (("en", " | Soie Clinics"), ("ar", " | عيادات سواي")):
            title = b[l]["title"]
            # the brand goes on only while the title stays within 60 characters
            out[l] = {"title": title + brand if len(title + brand) <= 60 else title, "description": b[l]["description"]}
        return out
    if t == "branch":
        b = info["branch"]
        name = b.get("name_short_en", b["name_en"])
        return {"en": {"title": f"Soie Clinics {b['name_en']} | Address, Hours & Map",
                       "description": f"Soie Clinics {name} branch: {b['street_en']}, {b['locality_en']}. Opening hours, phone, WhatsApp, directions and treatments available."},
                "ar": {"title": f"عيادات سواي {b['name_ar']} | العنوان والمواعيد والخريطة",
                       "description": f"فرع عيادات سواي في {b['name_ar']}: {b['street_ar']}، {b['locality_ar']}. مواعيد العمل والهاتف وواتساب والاتجاهات والعلاجات المتاحة."}}
    if t == "blog-index":
        return {"en": {"title": "Blog | Soie Clinics", "description": "Articles from Soie Clinics on laser hair removal, Botox and fillers, fractional CO2, INDIBA and cosmetic dentistry, to help you prepare for a consultation."},
                "ar": {"title": "المدونة | عيادات سواي", "description": "مقالات من عيادات سواي عن إزالة الشعر بالليزر والبوتوكس والفيلر والليزر الجزئي وإنديبا وتجميل الأسنان، لتساعدك على الاستعداد للاستشارة."}}
    en = {k: en_text_rules(v) for k, v in META[url]["en"].items()}
    d = dictionary()
    given = META[url].get("ar", {})
    ar = {k: given.get(k) or d.get(v, d.get(META[url]["en"][k], "")) for k, v in en.items()}
    for k in ar:
        if not ar[k]:
            ar[k] = en[k]
            MISSING.setdefault(en[k], set()).add(url + " <head>")
    return {"en": en, "ar": ar}


# ---------------------------------------------------------------- JSON-LD
def opening_hours():
    return [{"@type": "OpeningHoursSpecification", "dayOfWeek": s["days"], "opens": s["opens"], "closes": s["closes"]}
            for s in SITE["hours"]["spec"]]


def branch_node(b, lang):
    url = f"/branches/{b['id']}"
    u = abs_url(url_ar(url) if lang == "ar" else url)
    node = {
        "@type": "MedicalClinic", "@id": abs_url(url) + "#clinic",
        "name": f"{BRAND['name']} {b['name_en']}" if lang == "en" else f"{BRAND['name_ar']} {b['name_ar']}",
        "url": u, "telephone": b["phone"], "image": BRAND["image"],
        "parentOrganization": {"@id": ORG_ID},
        "address": {"@type": "PostalAddress",
                    "streetAddress": b["street_en"] if lang == "en" else b["street_ar"],
                    "addressLocality": b["locality_en"] if lang == "en" else b["locality_ar"],
                    "addressRegion": b["region"], "addressCountry": b["country"]},
        "openingHoursSpecification": opening_hours(),
    }
    if b.get("postal_code"):
        node["address"]["postalCode"] = b["postal_code"]
    if b.get("lat") and b.get("lng"):
        node["geo"] = {"@type": "GeoCoordinates", "latitude": b["lat"], "longitude": b["lng"]}
    if b.get("maps_url"):
        node["hasMap"] = b["maps_url"]
    if BRAND.get("email"):
        node["email"] = BRAND["email"]
    return node


def org_node(lang):
    node = {
        "@type": "MedicalClinic", "@id": ORG_ID,
        "name": BRAND["name"] if lang == "en" else BRAND["name_ar"],
        "alternateName": BRAND["name_ar"] if lang == "en" else BRAND["name"],
        "url": ORIGIN + ("/" if lang == "en" else "/ar"),
        "logo": BRAND["logo"], "image": BRAND["image"],
        "description": BRAND["tagline"] if lang == "en" else BRAND["tagline_ar"],
        "telephone": SITE["branches"][0]["phone"],
        "sameAs": [u for u in BRAND["social"].values() if u],
        "department": [branch_node(b, lang) for b in SITE["branches"]],
        "address": branch_node(SITE["branches"][0], lang)["address"],
        "openingHoursSpecification": opening_hours(),
    }
    if BRAND.get("email"):
        node["email"] = BRAND["email"]
    if BRAND.get("founding_year"):
        node["foundingDate"] = str(BRAND["founding_year"])
    return node


def text_of(fragment):
    return norm(H.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def faq_from_body(body):
    qs = re.findall(r"<summary>(.*?)</summary>\s*<div class=\"acc__a\">(.*?)</div>", body, re.S)
    if not qs:
        return None
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": text_of(q), "acceptedAnswer": {"@type": "Answer", "text": text_of(a)}} for q, a in qs]}


def breadcrumbs_from_body(body, lang):
    m = re.search(r'<nav class="crumbs[^"]*"[^>]*>(.*?)</nav>', body, re.S)
    if not m:
        return None
    items = []
    for href, label in re.findall(r'<a href="([^"]+)">(.*?)</a>', m.group(1)):
        items.append((abs_url(href) if href.startswith("/") else href, text_of(label)))
    last = re.findall(r"<span>([^<]+)</span>\s*$", m.group(1).strip())
    if last:
        items.append((None, text_of(last[0])))
    out = []
    for i, (u, n) in enumerate(items, 1):
        node = {"@type": "ListItem", "position": i, "name": n}
        if u:
            node["item"] = u
        out.append(node)
    return {"@type": "BreadcrumbList", "itemListElement": out}


def git_date(rel):
    r = subprocess.run(["git", "log", "--diff-filter=A", "--format=%aI", "--", rel], cwd=ROOT, capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    return lines[-1][:10] if lines else TODAY


def schema_for(url, info, lang, body, meta):
    page_url = abs_url(url_ar(url) if lang == "ar" else url)
    nodes = []
    t = info["type"]
    if url == "/":
        nodes.append(org_node(lang))
        nodes.append({"@type": "WebSite", "@id": ORIGIN + "/#website", "url": ORIGIN + "/", "name": BRAND["name"],
                      "inLanguage": ["en", "ar"], "publisher": {"@id": ORG_ID}})
    else:
        bc = breadcrumbs_from_body(body, lang)
        if bc:
            nodes.append(bc)
    if url != "/":
        wp = {"@type": "MedicalWebPage" if t in ("service", "device", "article") else "WebPage",
              "@id": page_url + "#page", "url": page_url, "name": meta[lang]["title"],
              "description": meta[lang]["description"], "inLanguage": lang,
              "isPartOf": {"@id": ORIGIN + "/#website"}, "publisher": {"@id": ORG_ID}, "dateModified": LASTMOD_MARK}
        if t in ("service", "device"):
            wp["mainEntity"] = {"@id": page_url + "#procedure"}
            wp["lastReviewed"] = CONTENT[info["slug"]]["last_reviewed"]
            wp["reviewedBy"] = {"@id": ORG_ID}
        if t == "article" and BLOG[info["slug"]].get("medical_review_done"):
            wp["reviewedBy"] = {"@id": ORG_ID}
            if BLOG[info["slug"]].get("reviewed_date"):
                wp["lastReviewed"] = BLOG[info["slug"]]["reviewed_date"]
        nodes.insert(0, wp)
    if t == "device":
        c = CONTENT[info["slug"]]
        nodes.append({"@type": "MedicalDevice", "@id": page_url + "#device",
                      "name": c["en"]["procedureName"].split(" laser")[0] if False else re.split(r" (laser|radiofrequency|fractional)", c["en"]["h1"])[0],
                      "description": c[lang]["sections"][0]["paras"][0]})
    if t in ("service", "device"):
        c = CONTENT[info["slug"]][lang]
        nodes.append({"@type": "MedicalProcedure", "@id": page_url + "#procedure", "name": c["procedureName"], "description": c["answer"],
                      "procedureType": "https://schema.org/" + CONTENT[info["slug"]].get("procedureType", "NoninvasiveProcedure"),
                      "url": page_url, "provider": {"@id": ORG_ID}, "inLanguage": lang})
    if t == "device":
        for m in re.finditer(r'<video[^>]*poster="([^"]+)"[^>]*data-src="([^"]+)"[^>]*aria-label="([^"]+)"', body, re.S):
            poster, src, label = m.groups()
            nodes.append({"@type": "VideoObject", "name": label, "description": label,
                          "thumbnailUrl": ORIGIN + poster, "contentUrl": ORIGIN + src,
                          "uploadDate": git_date(src.lstrip("/")), "publisher": {"@id": ORG_ID}})
    if t == "branch":
        nodes.append(branch_node(info["branch"], lang))
    if url == "/devices":
        nodes.append({"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": CONTENT[s][lang]["procedureName"],
             "url": abs_url(url_ar("/devices/" + s) if lang == "ar" else "/devices/" + s)}
            for i, s in enumerate(DEVICE_SERVICES, 1)]})
    if t == "article":
        b = BLOG[info["slug"]][lang]
        nodes.append({"@type": "Article", "headline": b["h1"], "description": b["description"],
                      "datePublished": BLOG[info["slug"]]["date"], "dateModified": LASTMOD_MARK, "inLanguage": lang,
                      "mainEntityOfPage": page_url, "image": abs_url(og_image(url, info)),
                      "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID}})
    faq = faq_from_body(body)
    if faq:
        nodes.append(faq)
    if not nodes:
        return ""
    data = {"@context": "https://schema.org", "@graph": nodes}
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "</script>"


# ---------------------------------------------------------------- OG images
def og_image(url, info):
    key = {"/": "home", "/about": "about", "/contact": "contact", "/before-after": "before-after",
           "/book": "book", "/faq": "faq", "/services": "services", "/devices": "devices", "/blog": "blog"}.get(url)
    t = info["type"]
    if not key:
        key = {"service": "svc-" + info.get("slug", ""), "device": "dev-" + info.get("slug", ""),
               "branch": "branch", "article": "blog"}.get(t, "default")
    return f"/assets/images/og/{key}.jpg"


def make_og(key, source):
    from PIL import Image
    dst = ROOT / "assets" / "images" / "og" / f"{key}.jpg"
    dst.parent.mkdir(parents=True, exist_ok=True)
    src = ROOT / source.lstrip("/")
    if not src.exists():
        src = ROOT / "assets/images/bg/home-1920.jpg"
    im = Image.open(src).convert("RGB")
    w, h = im.size
    r = max(1200 / w, 630 / h)
    im = im.resize((round(w * r), round(h * r)), Image.LANCZOS)
    left, top = (im.width - 1200) // 2, (im.height - 630) // 2
    im = im.crop((left, top, left + 1200, top + 630))
    logo = Image.open(ROOT / "assets/images/logo-cream.png").convert("RGBA")
    logo.thumbnail((150, 150))
    band = Image.new("RGBA", (1200, 630), (0, 0, 0, 0))
    from PIL import ImageDraw
    ImageDraw.Draw(band).rectangle((0, 470, 1200, 630), fill=(41, 38, 33, 170))
    im = Image.alpha_composite(im.convert("RGBA"), band)
    im.alpha_composite(logo, (40, 630 - logo.height - 20))
    im.convert("RGB").save(dst, quality=82, optimize=True, progressive=True)


def make_silk_og(key):
    from PIL import Image
    dst = ROOT / "assets" / "images" / "og" / f"{key}.jpg"
    im = Image.open(ROOT / "assets/images/silk/silk-poster-desktop.jpg").convert("RGB")
    w, h = im.size
    r = max(1200 / w, 630 / h)
    im = im.resize((round(w * r), round(h * r)), Image.LANCZOS)
    left, top = (im.width - 1200) // 2, (im.height - 630) // 2
    im = im.crop((left, top, left + 1200, top + 630)).convert("RGBA")
    logo = Image.open(ROOT / "assets/images/logo.png").convert("RGBA")
    logo.thumbnail((300, 300))
    im.alpha_composite(logo, ((1200 - logo.width) // 2, (630 - logo.height) // 2))
    im.convert("RGB").save(dst, quality=84, optimize=True, progressive=True)


def hero_source(html):
    m = re.search(r'class="hero-bg__media"[^>]*src="([^"]+)"', html) or re.search(r'poster="([^"]+)"', html) \
        or re.search(r'<img class="hero-bg__media" src="([^"]+)"', html)
    return m.group(1) if m else "/assets/images/bg/home-1920.jpg"


# ---------------------------------------------------------------- head
def head_block(url, info, lang, body, meta):
    m = meta[lang]
    en_u, ar_u = abs_url(url), abs_url(url_ar(url))
    self_u = ar_u if lang == "ar" else en_u
    img = ORIGIN + og_image(url, info)
    og_type = "article" if info["type"] == "article" else "website"
    loc, alt = ("ar_EG", "en_US") if lang == "ar" else ("en_US", "ar_EG")
    tags = [
        f"<title>{e(m['title'])}</title>",
        f'<meta name="description" content="{e(m["description"])}" />',
        f'<link rel="canonical" href="{self_u}" />',
        f'<link rel="alternate" hreflang="en" href="{en_u}" />',
        f'<link rel="alternate" hreflang="ar" href="{ar_u}" />',
        f'<link rel="alternate" hreflang="x-default" href="{en_u}" />',
        f'<meta property="og:type" content="{og_type}" />',
        f'<meta property="og:site_name" content="{BRAND["name"] if lang == "en" else BRAND["name_ar"]}" />',
        f'<meta property="og:locale" content="{loc}" />',
        f'<meta property="og:locale:alternate" content="{alt}" />',
        f'<meta property="og:title" content="{e(m["title"])}" />',
        f'<meta property="og:description" content="{e(m["description"])}" />',
        f'<meta property="og:url" content="{self_u}" />',
        f'<meta property="og:image" content="{img}" />',
        '<meta property="og:image:width" content="1200" />',
        '<meta property="og:image:height" content="630" />',
        '<meta name="twitter:card" content="summary_large_image" />',
        f'<meta name="twitter:title" content="{e(m["title"])}" />',
        f'<meta name="twitter:description" content="{e(m["description"])}" />',
        f'<meta name="twitter:image" content="{img}" />',
        schema_for(url, info, lang, body, meta),
    ]
    return "<!--SEO:start-->\n  " + "\n  ".join(t for t in tags if t) + "\n  <!--SEO:end-->"


# ---------------------------------------------------------------- translation
SKIP_TAGS = {"script", "style", "svg", "noscript"}
SKIP_ATTRS = re.compile(r"\sdata-i18n-ignore|\sdata-i18n-live|\stranslate=\"no\"")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
LATIN = re.compile(r"[A-Za-z]{2,}")


def translate_text(raw, d, where):
    text = H.unescape(raw)
    key = norm(text)
    if not key:
        return raw
    if key in d:
        lead = text[: len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()):]
        return lead + e(d[key]).replace("&#x27;", "'") + trail
    if LATIN.search(key) and not key.startswith(("+20", "http")) and key not in ("Soie Clinics", "WhatsApp →"):
        MISSING.setdefault(key, set()).add(where)
    return raw


def translate_attrs(tag, d, where):
    def rep(m):
        name, val = m.group(1), m.group(2)
        key = norm(H.unescape(val))
        if key in d:
            return f'{name}="{e(d[key])}"'
        if LATIN.search(key):
            MISSING.setdefault(key, set()).add(where + f" [{name}]")
        return m.group(0)
    return re.sub(r'\b(alt|aria-label|placeholder|title)="([^"]+)"', rep, tag)


def localise_link(m):
    attr, href = m.group(1), m.group(2)
    if not href.startswith("/") or href.startswith(("/ar/", "/assets", "//")) or href == "/ar" \
            or re.search(r"\.(css|js|png|jpe?g|webp|avif|svg|xml|txt|mp4|ico)(\?|$)", href):
        return m.group(0)
    return f'{attr}="{"/ar" if href == "/" else "/ar" + href}"'


def to_arabic(html, d, where):
    parts = re.split(r"(<!--.*?-->|<[^>]+>)", html, flags=re.S)
    out, skip = [], []
    for part in parts:
        if not part:
            continue
        if part.startswith("<!--"):
            out.append(part)
            continue
        if part.startswith("<"):
            m = re.match(r"<(/?)([a-zA-Z0-9]+)", part)
            if m:
                closing, tag = m.group(1) == "/", m.group(2).lower()
                if skip:
                    if tag == skip[-1][0] and not part.endswith("/>") and tag not in VOID:
                        skip[-1][1] += -1 if closing else 1
                        if skip[-1][1] == 0:
                            skip.pop()
                    out.append(part)
                    continue
                if not closing and (tag in SKIP_TAGS or SKIP_ATTRS.search(part)) and tag not in VOID and not part.endswith("/>"):
                    skip.append([tag, 1])
                    out.append(part)
                    continue
                part = translate_attrs(part, d, where)
                part = re.sub(r'\b(href)="([^"]*)"', localise_link, part)
            out.append(part)
            continue
        out.append(part if skip else translate_text(part, d, where))
    return "".join(out)


# ---------------------------------------------------------------- assemble
# Page header variants (redesign brief 5.1/5.2): B keeps a real clinic photo, A is the silk band.
PHOTO_PAGES = {"/contact", "/services/botox", "/services/laser", "/services/facial", "/services/skin-boosters",
               "/services/exosomes", "/services/body-contouring", "/services/laser-hair-removal", "/services/lymphatic-drainage"}


def header_variant(url):
    if url == "/" or (url.startswith("/devices/")):
        return None
    return "B" if url in PHOTO_PAGES else "A"


def apply_header(html, url):
    v = header_variant(url)
    if not v:
        return html
    m = re.search(r'<section class="page-hero[^"]*">', html)
    if not m:
        return html
    end = html.index("</section>", m.end())
    sec = html[m.start():end]
    sec = re.sub(r'\s*<svg class="page-hero__thread".*?</svg>', "", sec, flags=re.S)
    if v == "A":
        sec = re.sub(r'\s*<div class="page-hero__art".*?</(?:picture|video|img)>\s*(?:</picture>\s*)?</div>', "", sec, count=1, flags=re.S)
        sec = re.sub(r'\s*<div class="page-hero__art"[^>]*>\s*<img[^>]*/>\s*</div>', "", sec, count=1, flags=re.S)
        sec = re.sub(r'\s*<button class="film-toggle film-toggle--hero"[^>]*></button>', "", sec)
        cls = "page-hero page-hero--silk" + (" page-hero--compact" if url == "/book" else "")
    else:
        sec = sec.replace('sizes="(max-width: 780px) 90vw, 40vw"', 'sizes="(max-width: 780px) 100vw, 50vw"')
        cls = "page-hero page-hero--photo" + (" vu-hero" if url == "/contact" else "")
    sec = re.sub(r'^<section class="page-hero[^"]*">', f'<section class="{cls}">', sec)
    return html[:m.start()] + sec + html[end:]


def about_reception(html):
    if "/about" not in html[:200] and 'class="section about"' not in html:
        return html
    fig = ('<figure class="about__reception" data-reveal><picture>'
           '<source type="image/avif" srcset="/assets/images/bg/faq-960.avif 960w, /assets/images/bg/faq-1920.avif 1920w" sizes="(max-width: 780px) 100vw, 1200px" />'
           '<source type="image/webp" srcset="/assets/images/bg/faq-960.webp 960w, /assets/images/bg/faq-1920.webp 1920w" sizes="(max-width: 780px) 100vw, 1200px" />'
           '<img src="/assets/images/bg/faq-1920.jpg" srcset="/assets/images/bg/faq-960.jpg 960w, /assets/images/bg/faq-1920.jpg 1920w" '
           'sizes="(max-width: 780px) 100vw, 1200px" alt="The Soie Clinics team in conversation at the clinic" loading="lazy" decoding="async" width="1920" height="1200" />'
           '</picture></figure>')
    pair("The Soie Clinics team in conversation at the clinic", "فريق عيادات سواي في حديث داخل العيادة")
    if "<!--GEN:about-reception-->" not in html:
        html = html.replace('<ul class="about__points"', '<!--GEN:about-reception--><!--/GEN:about-reception-->\n          <ul class="about__points"', 1)
    return replace_region(html, "about-reception", fig)


HEAD_JS = ('<script>(function(r){r.className=r.className.replace("no-js","js");try{'
           'if(!sessionStorage.getItem("soie-intro")&&!matchMedia("(prefers-reduced-motion: reduce)").matches)'
           '{r.classList.add("m-intro");if(!location.hash&&"scrollRestoration" in history)history.scrollRestoration="manual";var i=new Image();i.onload=i.onerror=function(){r.classList.add("m-logo")};'
           'i.fetchPriority="high";i.src="/assets/images/logo.png"}}catch(e){}})(document.documentElement);</script>')


def finalize(url, info, src_html, lang):
    meta = page_meta(url, info)
    d = dictionary()
    src_html = re.sub(r'<script>(?:document\.documentElement\.className = [^<]*|\(function\(r\)\{r\.className[^<]*)</script>',
                      lambda _: HEAD_JS, src_html, count=1)
    src_html = re.sub(r'\s*<p class="footer__made">.*?</p>', "", src_html, flags=re.S)
    if lang == "en" and "data-footer-blog" not in src_html:
        pair("Blog", "المدونة")
        nav = re.search(r'<nav class="footer__nav"[^>]*>.*?</nav>', src_html, re.S)
        if nav:
            block = nav.group(0)
            link = '<a href="/blog" data-footer-blog>Blog</a>'
            faq = re.search(r'(\n?[ \t]*)<a href="/faq">[^<]*</a>', block)
            block = (block[:faq.end()] + faq.group(1) + link + block[faq.end():]) if faq else block.replace("</nav>", link + "</nav>")
            src_html = src_html[:nav.start()] + block + src_html[nav.end():]
    if lang == "en":
        # one closing band per page: when the page ends with its own band, the footer's band is hidden
        own_band = re.search(r'class="(?:section cta-band[^"]*|svc-close)"', src_html) is not None
        src_html = re.sub(r'<footer class="footer(?: footer--plain)?">',
                          '<footer class="footer footer--plain">' if own_band else '<footer class="footer">', src_html, count=1)
        src_html = apply_header(src_html, url)
        if url == "/services":
            src_html = re.sub(r'\s*<span class="cat-card__img"[^>]*></span>', "", src_html)
    if "/motion.js" not in src_html:
        src_html = src_html.replace('<script src="/script.js"></script>', '<script src="/script.js"></script>\n  <script src="/motion.js"></script>')
    if lang == "en":
        html = src_html
        if "<!--GEN:footer-branches-->" in html:
            html = replace_region(html, "footer-branches", footer_branches())
        # visible-text rules only (attribute values such as booking branch names stay)
        html = re.sub(r">([^<]+)<", lambda m: ">" + en_text_rules(m.group(1)) + "<", html)
        html = re.sub(r'\b(alt|aria-label|title|content)="([^"]*)"', lambda m: f'{m.group(1)}="{en_text_rules(m.group(2))}"', html)
    else:
        html = src_html
        if "<!--GEN:rv-block-->" in html:
            html = replace_region(html, "rv-block", reviews_block("ar"))
        html = RV_TAGGED_REGION.sub(lambda m: tagged_reviews(m.group(1), m.group(2), "ar"), html)
        # home hero line: Arabic on the Arabic page
        html = html.replace('<h1 id="hero-title" class="hero-silk__title" data-i18n-ignore lang="en">Unleash your beauty</h1>',
                            '<h1 id="hero-title" class="hero-silk__title">أطلقي جمالك</h1>', 1)
    mb = re.search(r"<body[^>]*>", html)
    head, rest = html[:mb.end()], html[mb.end():]
    body = rest
    if lang == "ar":
        rest = to_arabic(rest, d, url_ar(url))
        rest = rest.replace(
            re.search(r'<a class="language-switch"[^>]*>[^<]*</a>', rest).group(0),
            f'<a class="language-switch" data-lang-switch href="{url}" hreflang="en" lang="en">English</a>')
        rest = rest.replace("<!--I18N-->", '<!--I18N--><script src="/i18n-ar.js"></script><script src="/i18n-ar-content.js"></script>')
        # footer link reads "المقالات" (the blog itself is "المدونة" elsewhere)
        rest = re.sub(r'(<a href="/ar/blog" data-footer-blog>)[^<]*(</a>)', r"\1المقالات\2", rest)
        head = head.replace('<html lang="en"', '<html lang="ar" dir="rtl"')
        body = rest
    else:
        rest = re.sub(r'<a class="language-switch"[^>]*>[^<]*</a>',
                      f'<a class="language-switch" data-lang-switch href="{url_ar(url)}" hreflang="ar" lang="ar">العربية</a>', rest)
    head = re.sub(r"<!--SEO:start-->.*?<!--SEO:end-->", lambda _: head_block(url, info, lang, rest, meta), head, flags=re.S)
    head = re.sub(r"\n  <!--PRELOAD:start-->.*?<!--PRELOAD:end-->", "", head, flags=re.S)
    head = head.replace("<!--SEO:end-->", "<!--SEO:end-->\n  <!--PRELOAD:start-->" + preloads(url, lang) + "<!--PRELOAD:end-->", 1)
    return head + rest


def preloads(url, lang):
    font = ("/assets/fonts/ibm-plex-sans-arabic-500-arabic.woff2" if lang == "ar"
            else "/assets/fonts/cormorant-garamond-latin.woff2")
    out = f'<link rel="preload" href="{font}" as="font" type="font/woff2" crossorigin />'
    if url == "/":
        out += ('<link rel="preload" as="image" href="/assets/images/silk/silk-hero-mobile.jpg" media="(max-width: 780px)" fetchpriority="high" />'
                '<link rel="preload" as="image" href="/assets/images/silk/silk-hero-desktop.jpg" media="(min-width: 781px)" fetchpriority="high" />')
    return out


def build_dictionary_file():
    for c in CONTENT.values():
        pair(c["en"]["procedureName"], c["ar"]["procedureName"])
    for en_, ar_ in [("30 to 60 minutes", "من 30 إلى 60 دقيقة"), ("by concern and device", "حسب الحالة والجهاز"),
                     ("3 to 5 sessions", "من 3 إلى 5 جلسات")]:
        pair(en_, ar_)
    pair("Corridor leading to the treatment rooms at Soie Clinics", "ممر يؤدي إلى غرف العلاج في عيادات سواي")
    # pairs for the visible English rules (brand/address spellings) so old keys keep working
    for k, v in list(BASE_DICT.items()):
        k2 = en_text_rules(k)
        if k2 != k and k2 not in BASE_DICT:
            PAIRS[k2] = v
    for b in SITE["branches"]:
        pair(b["name_en"], b["name_ar"])
    js = ("/* Generated by tools/build.py from content/*.json. Do not edit by hand. */\n"
          "window.SoieArabic = Object.assign(window.SoieArabic || {}, "
          + json.dumps(PAIRS, ensure_ascii=False, indent=0) + ");\n")
    (ROOT / "i18n-ar-content.js").write_text(js, encoding="utf-8")


LASTMOD_MARK = "@@LASTMOD@@"
LASTMOD = {}


def page_fingerprint(html):
    """What a visitor or search engine reads on the page: title, description and the content of <main>.
    Header/footer chrome, asset version hashes and generator markers are left out, so a
    site-wide footer link or a CSS change does not move every page's lastmod."""
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    desc = re.search(r'<meta name="description" content="([^"]*)"', html)
    main = re.search(r"<main\b.*?</main>", html, re.S)
    main = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", main.group(0) if main else "", flags=re.S)
    # content only: visible text, image sources and alt text, link targets; class names and
    # wrappers (a restyle) do not count
    media = re.findall(r'<img\b[^>]*?\ssrc="([^"]*)"[^>]*?\salt="([^"]*)"', main)
    links = re.findall(r'<a\b[^>]*?\shref="([^"]*)"', main)
    text = H.unescape(re.sub(r"<[^>]+>", " ", main))
    s = " | ".join([title.group(1) if title else "", desc.group(1) if desc else "", text,
                    repr(media), repr(links)])
    s = re.sub(r"\?v=[0-9a-f]{6,}", "", s)
    return re.sub(r"\s+", " ", s).strip()


class GitHistory:
    """Dates of the commits that changed each built page, read once per build."""

    def __init__(self):
        r = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True, text=True)
        self.ok = r.returncode == 0 and r.stdout.strip() == "false"
        self.cat = None

    def blob(self, sha):
        if self.cat is None:
            self.cat = subprocess.Popen(["git", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.cat.stdin.write(sha.encode() + b"\n")
        self.cat.stdin.flush()
        head = self.cat.stdout.readline().split()
        if len(head) < 3:
            return ""
        data = self.cat.stdout.read(int(head[2]))
        self.cat.stdout.read(1)
        return data.decode("utf-8", "replace")

    def lastmod(self, rel, html):
        """Date of the newest commit whose version of `rel` looks different from the one before it,
        counting this build's output as the version to come. Pages whose fingerprint changed in this
        build (not committed yet) get today's date, which is the date of the commit that will carry it."""
        log = subprocess.run(["git", "log", "--format=@%cI", "--raw", "--no-abbrev", "--no-renames", "--", rel],
                             cwd=ROOT, capture_output=True, text=True).stdout
        commits, date = [], None
        for line in log.splitlines():
            if line.startswith("@"):
                date = line[1:11]
            elif line.startswith(":") and date:
                commits.append((date, line.split()[3]))
                date = None
        cur_fp, cur_date = page_fingerprint(html), None
        for when, sha in commits:
            if set(sha) == {"0"} or page_fingerprint(self.blob(sha)) != cur_fp:
                break
            cur_date = when
        return cur_date or datetime.datetime.now(datetime.timezone.utc).date().isoformat()


HISTORY = None


def stamp_lastmod(url, lang, html):
    """Fill the page's lastmod (sitemap) and JSON-LD dateModified with the same date."""
    global HISTORY
    if HISTORY is None:
        HISTORY = GitHistory()
        if not HISTORY.ok:
            print("warning: shallow or missing git history; keeping the lastmod values already in sitemap.xml")
    rel = out_path(url, lang).relative_to(ROOT).as_posix()
    if HISTORY.ok:
        when = HISTORY.lastmod(rel, html)
    else:
        old = re.search(rf"<loc>{re.escape(abs_url(url if lang == 'en' else url_ar(url)))}</loc><lastmod>([\d-]+)</lastmod>",
                        (ROOT / "sitemap.xml").read_text())
        when = old.group(1) if old else TODAY
    LASTMOD[(url, lang)] = when
    return html.replace(LASTMOD_MARK, when)


def sitemap(pages):
    rows = []
    for url in sorted(pages):
        for lang in ("en", "ar"):
            u = abs_url(url if lang == "en" else url_ar(url))
            rows.append(f"  <url><loc>{u}</loc><lastmod>{LASTMOD[(url, lang)]}</lastmod>"
                        f'<xhtml:link rel="alternate" hreflang="en" href="{abs_url(url)}"/>'
                        f'<xhtml:link rel="alternate" hreflang="ar" href="{abs_url(url_ar(url))}"/>'
                        f'<xhtml:link rel="alternate" hreflang="x-default" href="{abs_url(url)}"/></url>')
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(rows) + "\n</urlset>\n")


def llms(pages):
    lines = [f"# {BRAND['name']}", "",
             f"> {BRAND['name']} ({BRAND['name_ar']}) is an aesthetic, dental and wellness clinic in Cairo, Egypt, "
             "with branches in New Cairo and Mohandessin (Mohandseen). Treatments are planned after a medical assessment; "
             "results vary by person. Prices are not published: message a branch on WhatsApp for current prices.", "",
             "## Branches"]
    for b in SITE["branches"]:
        lines.append(f"- [{BRAND['name']} {b['name_en']}]({abs_url('/branches/' + b['id'])}): {b['street_en']}, "
                     f"{b['locality_en']}. Phone/WhatsApp {b['phone']}. {SITE['hours']['summary_en']}")
    lines += ["", "## Key pages",
              f"- [Services]({abs_url('/services')})", f"- [Devices]({abs_url('/devices')})",
              f"- [Before and after]({abs_url('/before-after')})", f"- [FAQ]({abs_url('/faq')})",
              f"- [Book an appointment]({abs_url('/book')}): choose a branch, treatment and time, then confirm on WhatsApp.",
              f"- [About]({abs_url('/about')})", f"- [Blog]({abs_url('/blog')})", f"- [Arabic site]({abs_url('/ar')})",
              "", "## Treatments"]
    for slug, c in CONTENT.items():
        u = f"/services/{slug}" if c["kind"] == "service" else f"/devices/{slug}"
        lines.append(f"- [{c['en']['procedureName']}]({abs_url(u)}): {c['en']['answer']}")
    lines += ["", "## Articles"]
    for b in BLOG.values():
        status = "reviewed by the Soie Clinics medical team" if b.get("medical_review_done") else "pending medical review"
        lines.append(f"- [{b['en']['title']}]({abs_url('/blog/' + b['slug'])}) ({status})")
    (ROOT / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


ASSET_REF = re.compile(r'((?:href|src)=")(/[\w\-]+\.(?:css|js))(?:\?v=[0-9a-f]+)?(")')


def version_assets():
    """Add ?v=<content hash> to every same-site CSS and JS reference, so browsers can
    cache those files for a year (vercel.json) and still get each new deploy at once."""
    import hashlib
    cache = {}
    def ver(m):
        f = ROOT / m.group(2).lstrip("/")
        if not f.exists():
            return m.group(0)
        if f not in cache:
            cache[f] = hashlib.sha1(f.read_bytes()).hexdigest()[:10]
        return f"{m.group(1)}{m.group(2)}?v={cache[f]}{m.group(3)}"
    for h in ROOT.rglob("*.html"):
        if any(part in ("node_modules", "docs", "tests", ".git") for part in h.relative_to(ROOT).parts):
            continue
        t = h.read_text(encoding="utf-8")
        n = ASSET_REF.sub(ver, t)
        if n != t:
            h.write_text(n, encoding="utf-8")


def main():
    build_dictionary_file()
    for slug, c in CONTENT.items():
        if slug in NEW_SERVICE_HERO:
            build_new_service(slug)
    for b in SITE["branches"]:
        build_branch(b)
    build_blog()
    edit_existing()
    pages = all_pages()
    build_dictionary_file()
    made = set()
    for url, info in pages.items():
        src = out_path(url, "en")
        html = src.read_text(encoding="utf-8")
        key = og_image(url, info).rsplit("/", 1)[1][:-4]
        if key not in made:
            src_img = hero_source(html)
            if header_variant(url) == "A" or "cat-" in src_img or url == "/":
                make_silk_og(key)
            else:
                make_og(key, src_img)
            made.add(key)
        en_html = stamp_lastmod(url, "en", finalize(url, info, html, "en"))
        src.write_text(en_html, encoding="utf-8")
        ar = out_path(url, "ar")
        ar.parent.mkdir(parents=True, exist_ok=True)
        ar.write_text(stamp_lastmod(url, "ar", finalize(url, info, en_html, "ar")), encoding="utf-8")
    build_dictionary_file()
    version_assets()
    sitemap(pages)
    llms(pages)
    report = ROOT / "content" / "missing-translations.txt"
    report.write_text("\n".join(f"{k}\t{', '.join(sorted(v))}" for k, v in sorted(MISSING.items())) + "\n", encoding="utf-8")
    print(f"pages: {len(pages)} x2, pairs: {len(PAIRS)}, missing translations: {len(MISSING)}")


if __name__ == "__main__":
    main()
