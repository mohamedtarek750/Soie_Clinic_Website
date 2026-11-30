#!/usr/bin/env python3
"""Preview this static site the way Vercel serves it (cleanUrls, redirects, rewrites in vercel.json)."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "vercel.json").read_text())


def pattern(source):
    rx = re.sub(r":(\w+)\(\.\*\)", r"(?P<\1>.*)", source)
    rx = re.sub(r":(\w+)", r"(?P<\1>[^/]+)", rx)
    return re.compile("^" + rx + "$")


REDIRECTS = [(pattern(r["source"]), r["destination"]) for r in CONFIG["redirects"] if "has" not in r]
REWRITES = [(pattern(r["source"]), r["destination"]) for r in CONFIG["rewrites"]]


def fill(dest, m):
    return re.sub(r":(\w+)", lambda k: m.group(k.group(1)), dest)


class SiteHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.route():
            super().do_GET()

    def do_HEAD(self):
        if not self.route():
            super().do_HEAD()

    def send_redirect(self, destination, query):
        if query:
            destination += "?" + query
        self.send_response(308)
        self.send_header("Location", destination)
        self.send_header("Content-Length", "0")
        self.end_headers()
        return True

    def route(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        for rx, dest in REDIRECTS:
            m = rx.match(path)
            if m:
                return self.send_redirect(fill(dest, m), parsed.query)
        if path != "/" and path.endswith("/"):
            return self.send_redirect(path.rstrip("/"), parsed.query)
        if path.endswith(".html"):  # cleanUrls
            return self.send_redirect(path[:-5] or "/", parsed.query)
        for rx, dest in REWRITES:
            m = rx.match(path)
            if m:
                self.path = fill(dest, m) + ("?" + parsed.query if parsed.query else "")
                return False
        if path != "/" and "." not in path.rsplit("/", 1)[-1] and (ROOT / (path.lstrip("/") + ".html")).exists():
            self.path = path + ".html" + ("?" + parsed.query if parsed.query else "")
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    handler = partial(SiteHandler, directory=str(ROOT))
    print(f"Serving {ROOT} at http://localhost:{args.port}")
    ThreadingHTTPServer(("", args.port), handler).serve_forever()


if __name__ == "__main__":
    main()
