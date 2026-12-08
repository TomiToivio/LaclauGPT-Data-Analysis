"""Opt-in public source review tool; never automatically feeds raw pages to RAG."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SOURCES = {
    "vaalit": "https://vaalit.fi/eduskuntavaalit",
    "wikipedia": "https://fi.wikipedia.org/wiki/Eduskuntavaalit",
}
WIKI_API = "https://fi.wikipedia.org/w/api.php?" + urlencode(
    {
        "action": "query",
        "prop": "extracts|revisions",
        "titles": "Eduskuntavaalit",
        "explaintext": 1,
        "exintro": 1,
        "exchars": 1200,
        "rvprop": "ids",
        "format": "json",
        "formatversion": 2,
    }
)
MAX_BYTES = 2_000_000


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


def fetch_review(source, opener=urlopen):
    """Fixed public pages only; bounded, dated review snapshot, not graph ingestion."""
    if source not in SOURCES:
        raise ValueError("Unknown source")
    url = WIKI_API if source == "wikipedia" else SOURCES[source]
    with opener(
        Request(url, headers={"User-Agent": "LaclauGPT-context-review/1.0"}), timeout=15
    ) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Public source response exceeds limit")
    revision = None
    if source == "wikipedia":
        page = json.loads(raw)["query"]["pages"][0]
        if page.get("missing"):
            raise ValueError("Wikipedia page missing")
        excerpt = page["extract"]
        revision = page["revisions"][0]["revid"]
    else:
        parser = PageText()
        parser.feed(raw.decode("utf-8"))
        excerpt = " ".join(parser.parts)
    return {
        "source_url": SOURCES[source],
        "request_url": url,
        "revision": revision,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "status": "needs_review",
        "text": excerpt[:12000],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=sorted(SOURCES))
    args = parser.parse_args()
    print(json.dumps(fetch_review(args.source), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
