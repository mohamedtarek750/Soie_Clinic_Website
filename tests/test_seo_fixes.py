"""Rules behind the SEO fixes (reviews, blog flag, sitemap dates, before/after captions).
Run: python3 -m unittest discover -s tests -v."""

import copy
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build  # noqa: E402


class DoctorNames(unittest.TestCase):
    def test_names_after_doctor_are_caught(self):
        for text in ("شكرًا دكتور عمر", "سويت البشرة مع الدكتورة دينا", "had my teeth done with Dr. Omar", "Doctor Dina was kind"):
            self.assertTrue(build.names_doctor(text), text)

    def test_ordinary_mentions_of_doctors_pass(self):
        for text in ("والدكتور متعاون واحترافي جدًا", "الدكاترة متعاونين", "I like the doctor because she treated me well",
                     "the doctors are professional"):
            self.assertFalse(build.names_doctor(text), text)

    def test_displayed_reviews_never_name_a_doctor(self):
        shown = build.displayed_reviews()
        self.assertTrue(shown)
        for r in shown:
            for k in ("text", "text_en", "text_ar"):
                self.assertFalse(build.names_doctor(r.get(k)), r["image"])

    def test_build_stops_when_a_shown_review_names_a_doctor(self):
        saved = build.REVIEWS
        try:
            bad = copy.deepcopy(saved)
            r = next(x for x in bad if x["source"] == "Google" and not x.get("names_doctor"))
            r["text"] += " شكرًا دكتور عمر"
            build.REVIEWS = bad
            with self.assertRaises(SystemExit):
                build.displayed_reviews()
        finally:
            build.REVIEWS = saved

    def test_withheld_screenshots_are_not_published(self):
        for r in json.loads((ROOT / "content" / "reviews.json").read_text()):
            if r.get("names_doctor"):
                self.assertTrue(r["image"].startswith("docs/"), r["image"])
                self.assertFalse((ROOT / "assets" / "images" / "reviews" / Path(r["image"]).name).exists())


class TaggedReviews(unittest.TestCase):
    def test_nothing_renders_without_tagged_reviews(self):
        out = build.tagged_reviews("service", "laser-hair-removal")
        self.assertNotIn("rv-item", out)

    def test_tagged_reviews_are_text_with_a_source_and_a_limit(self):
        saved = build.REVIEWS
        try:
            data = copy.deepcopy(saved)
            for r in data:
                r["branch"] = "new-cairo"
            build.REVIEWS = data
            out = build.tagged_reviews("branch", "new-cairo")
            self.assertEqual(out.count('class="rv-item"'), 6)
            self.assertIn("Google review", out)
            self.assertNotIn("Review", re.sub(r"Google review", "", out))
        finally:
            build.REVIEWS = saved


class BlogFlag(unittest.TestCase):
    def test_pending_label_until_the_flag_is_set(self):
        b = {"date": "2026-11-30", "medical_review_done": False, "reviewed_date": None}
        self.assertIn("Pending medical review", build.article_status(b))
        b.update(medical_review_done=True, reviewed_date="2026-12-01")
        out = build.article_status(b)
        self.assertNotIn("Pending", out)
        self.assertIn("Reviewed by the Soie Clinics medical team", out)
        self.assertIn('datetime="2026-12-01"', out)

    def test_no_article_flag_is_set_by_the_build(self):
        for p in (ROOT / "content" / "blog").glob("*.json"):
            self.assertIn("medical_review_done", json.loads(p.read_text()))


class BeforeAfter(unittest.TestCase):
    CASE = {"image": "/assets/images/ba-botox.jpg", "category": "botox", "label": "Before & After", "treatment": "Botox",
            "sessions": None, "interval": None, "branch": None, "alt": "Botox before and after", "width": 10, "height": 10}

    def test_caption_shows_only_filled_fields(self):
        self.assertNotIn("ba__meta", build.ba_caption(self.CASE))
        filled = dict(self.CASE, sessions=3, interval="8 weeks", branch="new-cairo")
        out = build.ba_caption(filled)
        self.assertIn("3 sessions", out)
        self.assertIn("8 weeks between photos", out)
        self.assertIn("New Cairo branch", out)

    def test_new_categories_wait_for_a_case(self):
        saved = build.CASES
        try:
            filters, _ = build.ba_gallery()
            self.assertNotIn('data-filter="nutrition"', filters)
            build.CASES = dict(saved, items=saved["items"] + [dict(self.CASE, category="nutrition")])
            filters, _ = build.ba_gallery()
            self.assertIn('data-filter="nutrition"', filters)
        finally:
            build.CASES = saved

    def test_alt_text_names_the_treatment(self):
        html = (ROOT / "before-after.html").read_text()
        for it in json.loads((ROOT / "content" / "before-after.json").read_text())["items"]:
            alt = re.search(rf'<img src="{re.escape(it["image"])}" alt="([^"]*)"', html).group(1)
            self.assertIn(it["treatment"].lower(), alt.lower())


class SitemapDates(unittest.TestCase):
    def test_restyle_does_not_count_but_text_does(self):
        a = '<title>T</title><main><p class="x">Hello</p></main>'
        self.assertEqual(build.page_fingerprint(a), build.page_fingerprint(a.replace('class="x"', 'class="y"')))
        self.assertNotEqual(build.page_fingerprint(a), build.page_fingerprint(a.replace("Hello", "Hi")))

    def test_lastmod_values_differ_and_match_json_ld(self):
        sm = (ROOT / "sitemap.xml").read_text()
        rows = re.findall(r"<loc>https://www\.soie-clinics\.com([^<]*)</loc><lastmod>([^<]+)</lastmod>", sm)
        self.assertEqual(len(rows), 76)
        self.assertGreater(len({d for _, d in rows}), 1)
        for path, d in rows:
            f = build.out_path(path[3:] or "/", "ar") if path.startswith("/ar") else build.out_path(path or "/", "en")
            for dm in re.findall(r'"dateModified":"([^"]+)"', f.read_text()):
                self.assertEqual(dm, d, path)


if __name__ == "__main__":
    unittest.main()
