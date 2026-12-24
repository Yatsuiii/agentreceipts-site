"""Tests for policy pages, navigation links, sitemap, and truthfulness invariants."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"

HTML_PAGES = {
    "/": PUBLIC / "index.html",
    "/counterfoil/": PUBLIC / "counterfoil" / "index.html",
    "/terms/": PUBLIC / "terms" / "index.html",
    "/privacy/": PUBLIC / "privacy" / "index.html",
    "/refund/": PUBLIC / "refund" / "index.html",
}


class LinkCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.canonicals = []
        self.stylesheets = []
        self._skip_text = False
        self._text_parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip_text = True
        attr_map = dict(attrs)
        if tag == "a" and "href" in attr_map:
            self.links.append(attr_map["href"])
        if tag == "link":
            rel = attr_map.get("rel", "")
            href = attr_map.get("href", "")
            if rel == "canonical":
                self.canonicals.append(href)
            if rel == "stylesheet":
                self.stylesheets.append(href)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip_text = False

    def handle_data(self, data):
        if not self._skip_text:
            self._text_parts.append(data)

    @property
    def visible_text(self):
        return " ".join(self._text_parts)


class PolicyPagesTests(unittest.TestCase):
    def test_all_policy_pages_exist_and_parse_cleanly(self):
        for route, path in HTML_PAGES.items():
            self.assertTrue(path.is_file(), f"Missing page for {route}: {path}")
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, f"Em dash found in {path}")
            parser = LinkCollector()
            parser.feed(text)
            self.assertEqual(
                parser.canonicals,
                [f"https://agentreceipts.tech{route}"],
                f"Canonical mismatch on {path}",
            )
            self.assertTrue(parser.stylesheets, f"Missing stylesheet link on {path}")

    def test_footer_links_and_internal_targets_resolve(self):
        required_footer_routes = {"/terms/", "/privacy/", "/refund/", "/counterfoil/"}
        for route, path in HTML_PAGES.items():
            text = path.read_text(encoding="utf-8")
            parser = LinkCollector()
            parser.feed(text)
            href_set = set(parser.links)
            self.assertTrue(
                required_footer_routes.issubset(href_set),
                f"Missing legal/product footer links on {route}: {required_footer_routes - href_set}",
            )
            for href in parser.links:
                if href.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                if href.startswith("/"):
                    rel = href.lstrip("/")
                    target = PUBLIC / rel / "index.html" if href.endswith("/") else PUBLIC / rel
                else:
                    target = (path.parent / href.split("?")[0].split("#")[0]).resolve()
                self.assertTrue(target.exists(), f"Broken internal link {href} on {route} -> {target}")

    def test_sitemap_includes_all_public_routes(self):
        tree = ET.parse(PUBLIC / "sitemap.xml")
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = {el.text for el in tree.getroot().findall("s:url/s:loc", ns)}
        expected = {f"https://agentreceipts.tech{route}" for route in HTML_PAGES}
        self.assertEqual(locs, expected)

    def test_no_street_address_pin_and_no_active_processor_overclaims(self):
        forbidden_address_patterns = [
            re.compile(r"\bhouse\s+no\.?\b", re.IGNORECASE),
            re.compile(r"\b[1-9]\d{5}\b"),
            re.compile(r"\bp\.?o\.?\s+box\b", re.IGNORECASE),
        ]
        forbidden_overclaims = [
            "processed by our merchant of record, dodo payments",
            "billed via skydo",
            "handled directly by our merchant of record, dodo payments",
            "through the dodo payments billing portal",
        ]
        for route, path in HTML_PAGES.items():
            raw = path.read_text(encoding="utf-8")
            parser = LinkCollector()
            parser.feed(raw)
            visible = parser.visible_text
            low = raw.lower()
            for pat in forbidden_address_patterns:
                self.assertIsNone(
                    pat.search(visible),
                    f"Postal/street address pattern ({pat.pattern}) found on {route}",
                )
            for claim in forbidden_overclaims:
                self.assertNotIn(claim, low, f"Unverified active-processor claim ({claim}) on {route}")

    def test_policy_pages_state_approved_terms_and_conditional_rails_truthfully(self):
        terms = HTML_PAGES["/terms/"].read_text(encoding="utf-8").lower()
        privacy = HTML_PAGES["/privacy/"].read_text(encoding="utf-8").lower()
        refund = HTML_PAGES["/refund/"].read_text(encoding="utf-8").lower()

        # City/state operator only
        self.assertIn("jhalawar, rajasthan, india", terms)
        self.assertIn("jhalawar, rajasthan, india", privacy)

        # Conditional/planned billing rails (not active today)
        self.assertIn("not active on this website yet", terms)
        self.assertIn("planned: dodo payments", terms)
        self.assertIn("planned: skydo", terms)
        self.assertIn("does not collect payment card details or process online payments today", privacy)
        self.assertIn("neither payment processor is active yet", privacy)
        self.assertIn("no online checkout is active on this site yet", refund)

        # Active email & outreach disclosures on Privacy Policy
        self.assertIn("sendcorex", privacy)
        self.assertIn("native webmail", privacy)
        self.assertIn("cloudflare", privacy)
        self.assertIn("google", privacy)
        self.assertIn("suppression", privacy)
        self.assertIn("unsubscribe", privacy)
        self.assertNotIn("outbound smtp mail transport used for business correspondence", privacy)

        # Approved terms: 3-month cap, laws of India, cancel anytime before renewal, 14-day defect guarantee
        self.assertIn("three (3) months", terms)
        self.assertIn("laws of india", terms)
        self.assertIn("enforcement hook", terms)
        self.assertIn("cancel anytime before the next billing date", refund)
        self.assertIn("first 14 days of month 1", refund)
        self.assertIn("5 business days", refund)


if __name__ == "__main__":
    unittest.main()
