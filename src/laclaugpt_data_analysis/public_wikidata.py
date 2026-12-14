"""Refresh a public catalogue independently of collection and restricted replay."""

import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def fetch_public_batch(registry, *, languages=("en", "fi", "hu"), opener=urlopen):
    """Fetch one batch from the separately reviewed public KB. Never pass a run-derived registry."""
    ids = sorted(
        {
            entry["qid"]
            for entry in registry.values()
            if entry.get("approved_public") is True
            and entry.get("version")
            and re.fullmatch(r"Q[1-9]\d*", str(entry.get("qid", "")))
        }
    )
    if not ids:
        return {}
    if (
        len(ids) > 50
        or not languages
        or any(not re.fullmatch("[a-z-]+", lang) for lang in languages)
    ):
        raise ValueError("use up to 50 QIDs and explicit language codes")
    query = urlencode(
        dict(
            action="wbgetentities",
            format="json",
            ids="|".join(ids),
            props="info|labels|descriptions|aliases|claims",
            languages="|".join(languages),
            maxlag=5,
        )
    )
    request = Request(
        "https://www.wikidata.org/w/api.php?" + query,
        headers={"User-Agent": "LaclauGPT/1.0 (https://github.com/TomiToivio/LaclauGPT)"},
    )
    with opener(request, timeout=20) as response:
        payload = json.load(response)
    if "error" in payload or not isinstance(payload.get("entities"), dict):
        raise ValueError("Wikidata refresh failed; retain the previous snapshot")
    return {
        q: e
        for q, e in payload["entities"].items()
        if q in ids and e.get("id") == q and e.get("lastrevid") and "missing" not in e
    }
