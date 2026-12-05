#!/usr/bin/env python3
"""Site checks: internal links, JSON-LD, hreflang/canonical, static Arabic, redirects.

  python3 tools/check.py      # exits 1 on any failure
"""
import html as H
import json
import re
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from serve import SiteHandler  # noqa: E402
from build import names_doctor  # noqa: E402

ORIGIN = "https://www.soie-clinics.com"
fails = []


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SiteHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    opener = build_opener(NoRedirect)

    def get(path):
        try:
            r = opener.open(Request(base + path))
            return r.status, r.headers.get("Location"), r.read().decode("utf-8", "replace")
        except HTTPError as err:
            return err.code, err.headers.get("Location"), ""

    sitemap = (ROOT / "sitemap.xml").read_text()
    urls = [u[len(ORIGIN):] or "/" for u in re.findall(r"<loc>([^<]+)</loc>", sitemap)]
    lastmods = dict((u[len(ORIGIN):] or "/", d) for u, d in re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>", sitemap))
    if len(set(lastmods.values())) < 2:
        fails.append("sitemap: every URL has the same lastmod")
    seen_links = set()
    for path in urls:
        status, _, html = get(path)
        if status != 200:
            fails.append(f"{path}: HTTP {status}")
            continue
        # titles and descriptions: within search result limits, social titles in step
        title = H.unescape(re.search(r"<title>(.*?)</title>", html, re.S).group(1))
        desc = re.search(r'<meta name="description" content="([^"]*)"', html)
        desc = H.unescape(desc.group(1)) if desc else ""
        if len(title) > 60:
            fails.append(f"{path}: title is {len(title)} characters (max 60)")
        if not desc or len(desc) > 160:
            fails.append(f"{path}: description is {len(desc)} characters (max 160)")
        for prop in ('property="og:title"', 'name="twitter:title"'):
            m = re.search(rf'<meta {prop} content="([^"]*)"', html)
            if not m or H.unescape(m.group(1)) != title:
                fails.append(f"{path}: {prop} differs from <title>")
        # every footer links to the blog
        foot = re.search(r'<nav class="footer__nav".*?</nav>', html, re.S)
        if not foot or not re.search(r'href="(?:/ar)?/blog"', foot.group(0)):
            fails.append(f"{path}: footer has no Blog link")
        # no doctor named anywhere a visitor can read
        visible = H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style|svg)\b.*?</\1>", " ", html, flags=re.S)))
        if names_doctor(visible):
            fails.append(f"{path}: page text names a doctor")
        # JSON-LD dateModified follows the sitemap lastmod
        for dm in set(re.findall(r'"dateModified":"([^"]+)"', html)):
            if dm != lastmods.get(path):
                fails.append(f"{path}: dateModified {dm} but sitemap lastmod {lastmods.get(path)}")
        ar = path == "/ar" or path.startswith("/ar/")
        if ar:
            if '<html lang="ar" dir="rtl"' not in html:
                fails.append(f"{path}: not lang=ar dir=rtl")
            h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
            if path != "/ar" and (not h1 or not re.search(r"[؀-ۿ]", h1.group(1))):
                fails.append(f"{path}: H1 not Arabic")
            title = re.search(r"<title>(.*?)</title>", html).group(1)
            if not re.search(r"[؀-ۿ]", title):
                fails.append(f"{path}: title not Arabic")
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', html)
        if not canon or canon.group(1) != ORIGIN + path:
            fails.append(f"{path}: canonical {canon.group(1) if canon else None}")
        for lang in ("en", "ar", "x-default"):
            if f'hreflang="{lang}"' not in html:
                fails.append(f"{path}: missing hreflang {lang}")
        if ".html" in " ".join(re.findall(r'href="(/[^"]*)"', html)):
            fails.append(f"{path}: internal link with .html")
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
            try:
                data = json.loads(block)
                text = json.dumps(data)
                if '"@context": "https://schema.org"' not in text:
                    fails.append(f"{path}: JSON-LD without schema.org context")
                if '"@type": "Review"' in text or "AggregateRating" in text:
                    fails.append(f"{path}: review schema present")
            except ValueError as err:
                fails.append(f"{path}: invalid JSON-LD {err}")
        if "—" in re.sub(r"<script.*?</script>", "", html, flags=re.S):
            fails.append(f"{path}: em dash")
        if re.search(r"</div>\s*<div class=\"bookbar\"[^>]*>\s*<a [^>]*>[^<]*</a>\s*</dialog>", html):
            fails.append(f"{path}: booking dialog markup mismatched")
        for href in re.findall(r'(?:href|src)="(/[^"#?]*)', html):
            seen_links.add(href)
    for href in sorted(seen_links):
        status, loc, _ = get(href)
        if status != 200:
            fails.append(f"broken internal link {href}: HTTP {status} -> {loc}")
    for old, new in [("/service-laser.html", "/services/laser"), ("/service-botox", "/services/botox"),
                     ("/about.html", "/about"), ("/index.html", "/"), ("/devices/index.html", "/devices"),
                     ("/device-cutera.html", "/devices/cutera-excel-hr"), ("/faq.html", "/faq")]:
        status, loc, _ = get(old)
        if status not in (301, 308) or loc != new:
            fails.append(f"redirect {old}: {status} -> {loc} (want {new})")
    # unknown review tags and case details are listed for the owner
    todo = " ".join(json.loads((ROOT / "site-data.json").read_text())["TODO"])
    for r in json.loads((ROOT / "content" / "reviews.json").read_text()):
        if r["source"] == "Google" and not r.get("names_doctor") and (r.get("branch") is None or not r.get("services")):
            if r["image"].rsplit("/", 1)[1] not in todo:
                fails.append(f"TODO: review {r['image']} has missing tags but no TODO entry")
    for it in json.loads((ROOT / "content" / "before-after.json").read_text())["items"]:
        if any(not it.get(k) for k in ("treatment", "sessions", "interval", "branch")):
            if it["image"].rsplit("/", 1)[1] not in todo:
                fails.append(f"TODO: case {it['image']} has missing fields but no TODO entry")
    cfg = json.loads((ROOT / "vercel.json").read_text())
    hosts = [r for r in cfg["redirects"] if r.get("has") and r["has"][0]["value"] == "soie-clinc.vercel.app"]
    if not hosts or not hosts[0]["permanent"]:
        fails.append("vercel.app host redirect missing")
    server.shutdown()
    print(f"checked {len(urls)} pages, {len(seen_links)} internal links")
    print("\n".join(fails) or "all checks passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
