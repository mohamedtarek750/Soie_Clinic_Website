#!/usr/bin/env python3
"""One-time structural migration of the hand-written English pages.

Safe to re-run: every step checks whether it already happened.
After this, tools/build.py owns the <head> SEO block, footer branches,
language switch, generated service/device content and all Arabic pages.
"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ["botox", "dermal-filler", "dentistry", "laser", "facial", "hydrafacial",
            "skin-boosters", "peeling", "exosomes", "body-contouring", "veneers"]
ROOT_PAGES = ["about", "services", "before-after", "faq", "contact", "book", "products"]


def sh(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def move_services():
    (ROOT / "services").mkdir(exist_ok=True)
    for slug in SERVICES:
        old = ROOT / f"service-{slug}.html"
        if old.exists():
            sh("git", "mv", str(old), f"services/{slug}.html")


def pages():
    out = [ROOT / "index.html"] + [ROOT / f"{p}.html" for p in ROOT_PAGES]
    out += [ROOT / "services" / f"{s}.html" for s in SERVICES]
    out += [ROOT / "devices" / "index.html"] + sorted((ROOT / "devices").glob("*/index.html"))
    return out


def link_target(href):
    """Map an internal href to its clean, root-absolute URL."""
    m = re.match(r'^/?([a-z0-9-]+)\.html(\?[^"#]*)?(#[^"]*)?$', href)
    if not m:
        return href
    name, query, frag = m.group(1), m.group(2) or "", m.group(3) or ""
    if name == "index":
        path = "/"
    elif name.startswith("service-") and name[8:] in SERVICES:
        path = "/services/" + name[8:]
    elif name in ROOT_PAGES:
        path = "/" + name
    else:
        return href
    return path + query + frag


SEO_TAGS = re.compile(
    r'\s*(<title>.*?</title>'
    r'|<meta name="(?:description|author|twitter:[a-z]+)"[^>]*>'
    r'|<meta property="og:[a-z_:]+"[^>]*>'
    r'|<link rel="canonical"[^>]*>'
    r'|<script type="application/ld\+json">.*?</script>)',
    re.S)


def head_meta(html):
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    desc = re.search(r'<meta name="description" content="([^"]*)"', html)
    return (title.group(1).strip() if title else "", desc.group(1) if desc else "")


def migrate(path, meta):
    html = path.read_text(encoding="utf-8")
    url = "/" + str(path.relative_to(ROOT)).replace("index.html", "").replace(".html", "")
    url = url.rstrip("/") or "/"

    # 1. capture and strip the old head SEO tags, leave one marker block
    if "<!--SEO:start-->" not in html:
        t, d = head_meta(html)
        meta[url] = {"en": {"title": t.replace("&amp;", "&"), "description": d.replace("&amp;", "&")}}
        html = SEO_TAGS.sub("", html)
        html = html.replace('<meta name="theme-color" content="#f4f1eb" />',
                            '<meta name="theme-color" content="#f4f1eb" />\n  <!--SEO:start--><!--SEO:end-->', 1)

    # 2. no more client-side language swap
    html = re.sub(r'<script>document\.documentElement\.className = .*?</script>',
                  '<script>document.documentElement.className = document.documentElement.className.replace("no-js", "js");</script>',
                  html, count=1)
    html = re.sub(r'<div class="language-switch"[^>]*>.*?</div>',
                  '<a class="language-switch" data-lang-switch href="/ar" hreflang="ar" lang="ar">العربية</a>',
                  html, count=1, flags=re.S)
    html = re.sub(r'\s*<script src="/?i18n-ar\.js"></script>', "", html)
    html = re.sub(r'<script src="/?i18n\.js"></script>', '<!--I18N--><script src="/i18n.js"></script>', html)
    html = html.replace("<!--I18N--><!--I18N-->", "<!--I18N-->")

    # 3. root-absolute, extension-less internal links and assets
    html = re.sub(r'href="([^"]+)"', lambda m: f'href="{link_target(m.group(1))}"', html)
    html = re.sub(r'(?<![/\w.-])(assets/)', r"/\1", html)
    html = re.sub(r'(href|src)="(style|signature|i18n|devices)\.css"', r'\1="/\2.css"', html)
    html = re.sub(r'src="(script|i18n)\.js"', r'src="/\1.js"', html)

    # 4. booking dialog: close the panel and the dialog, keep the bookbar outside it
    html = re.sub(
        r'(<p class="bk__wa-note">.*?</p>\s*</div>)\s*</div>\s*(<div class="bookbar" data-bookbar hidden>\s*<a [^>]*>[^<]*</a>)\s*</dialog>',
        r'\1\n  </dialog>\n\n  \2\n  </div>', html, flags=re.S)

    # 5. brand name
    html = re.sub(r"Soie Clinic(?!s)", "Soie Clinics", html)

    # 6. generated regions
    if "<!--GEN:footer-branches-->" not in html:
        html = re.sub(r'(<div class="footer__contact">).*?(</div>\s*</div>\s*<div class="footer__bottom">)',
                      r'\1<!--GEN:footer-branches--><!--/GEN:footer-branches-->\2', html, count=1, flags=re.S)
    if path.parent.name == "services" and "<!--GEN:body-->" not in html:
        html = re.sub(r'(<div class="svc__body">).*?(</div>\s*<aside class="svc__aside">)',
                      r'\1<!--GEN:body--><!--/GEN:body-->\2', html, count=1, flags=re.S)
        html = re.sub(r'<h1 class="page-hero__title"([^>]*)>.*?</h1>\s*<p class="page-hero__lede"([^>]*)>.*?</p>',
                      r'<!--GEN:hero--><!--/GEN:hero-->', html, count=1, flags=re.S)
    if path.parent.parent.name == "devices" and "<!--GEN:device-->" not in html:
        html = re.sub(r'<section class="device-faq".*?</section>',
                      '<!--GEN:device--><!--/GEN:device-->', html, count=1, flags=re.S)
        html = re.sub(r'(<h1 class="page-hero__title">.*?</h1>)', r'<!--GEN:hero--><!--/GEN:hero-->', html, count=1, flags=re.S)
    path.write_text(html, encoding="utf-8")


def main():
    move_services()
    meta_path = ROOT / "content" / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    for p in pages():
        migrate(p, meta)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    # brand rename in the dictionary (keys must keep matching the English text)
    d = ROOT / "i18n-ar.js"
    s = d.read_text(encoding="utf-8")
    s = re.sub(r"Soie Clinic(?!s)", "Soie Clinics", s).replace("عيادة سواي", "عيادات سواي")
    d.write_text(s, encoding="utf-8")
    for f in ["README.md", "assets/images/bg/CREDITS.txt"]:
        p = ROOT / f
        p.write_text(re.sub(r"Soie Clinic(?!s)", "Soie Clinics", p.read_text()))


if __name__ == "__main__":
    main()
