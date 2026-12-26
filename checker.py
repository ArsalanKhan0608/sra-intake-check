#!/usr/bin/env python3
"""Public HTML signal checker for UK legal websites (non-legal-advice).

Inspects static HTML for basic enquiry-readiness and public link signals:
- <title>, meta description, H1 count, hreflang alternates
- Clickable tel: and WhatsApp (wa.me / api.whatsapp.com) links
- Presence of an SRA Digital Badge script reference (best-effort HTML signal)
- Links mentioning complaints or fees/transparency pages

Respects robots.txt before fetching and uses an honest User-Agent.
Output is a public HTML signal check only — NOT legal, regulatory, or SRA compliance advice.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

USER_AGENT = "SraIntakeCheck/0.1 (+https://valengrid.com; public-html-signal-check)"
SRA_BADGE_RE = re.compile(r"yoshki\.com|sra-badge|digitalbadge", re.I)
COMPLAINT_RE = re.compile(r"complaint|legal\s*ombudsman", re.I)
FEES_RE = re.compile(r"\b(fees|pricing|costs|transparency)\b", re.I)


class SignalParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self._in_title = False
        self.title_parts = []
        self.meta_description = None
        self.h1_count = 0
        self.hreflang = []
        self.tel_links = 0
        self.whatsapp_links = 0
        self.sra_badge_script = False
        self.complaints_link = False
        self.fees_link = False
        self._current_href = None
        self._current_anchor_text = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t == "title":
            self._in_title = True
        elif t == "h1":
            self.h1_count += 1
        elif t == "meta" and a.get("name", "").lower() == "description":
            content = a.get("content", "").strip()
            if content:
                self.meta_description = content
        elif t == "link" and "alternate" in a.get("rel", "").lower() and a.get("hreflang"):
            self.hreflang.append(a["hreflang"].strip())
        elif t == "script":
            src = a.get("src", "")
            if SRA_BADGE_RE.search(src):
                self.sra_badge_script = True
        elif t == "a":
            href = a.get("href", "").strip()
            low = href.lower()
            if low.startswith("tel:"):
                self.tel_links += 1
            if "wa.me/" in low or "api.whatsapp.com/" in low:
                self.whatsapp_links += 1
            self._current_href = href
            self._current_anchor_text = []

    def handle_endtag(self, tag):
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "a" and self._current_href is not None:
            blob = self._current_href + " " + " ".join(self._current_anchor_text)
            if COMPLAINT_RE.search(blob):
                self.complaints_link = True
            if FEES_RE.search(blob):
                self.fees_link = True
            self._current_href = None
            self._current_anchor_text = []

    def handle_data(self, data):
        if self._in_title:
            self.title_parts.append(data)
        if self._current_href is not None:
            self._current_anchor_text.append(data)


def analyze_html(html: str) -> dict:
    parser = SignalParser()
    parser.feed(html)
    title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip() or None
    sra_script = parser.sra_badge_script or bool(SRA_BADGE_RE.search(html))
    return {
        "title": title,
        "has_meta_description": parser.meta_description is not None,
        "h1_count": parser.h1_count,
        "hreflang": sorted(set(parser.hreflang)),
        "has_clickable_tel": parser.tel_links > 0,
        "has_whatsapp_link": parser.whatsapp_links > 0,
        "sra_badge_script_signal": sra_script,
        "complaints_link_signal": parser.complaints_link,
        "fees_link_signal": parser.fees_link,
        "disclaimer": "Public HTML signal check only — not legal or regulatory compliance advice.",
    }


def allowed_by_robots(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        return True


def fetch_and_check(url: str, timeout: int = 15) -> dict:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http/https URLs are supported.")
    if not allowed_by_robots(url):
        return {"url": url, "ok": False, "error": "blocked_by_robots_txt"}
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read(2_000_000).decode("utf-8", errors="ignore")
            data = analyze_html(html)
            return {"url": url, "ok": True, "status": resp.status, **data}
    except urllib.error.HTTPError as e:
        return {"url": url, "ok": False, "status": e.code, "error": f"http_{e.code}"}
    except Exception as e:
        return {"url": url, "ok": False, "error": f"{type(e).__name__}: {e}"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Check public HTML intake signals (non-legal-advice).")
    ap.add_argument("url", help="Target http/https URL")
    args = ap.parse_args()
    print(json.dumps(fetch_and_check(args.url), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
