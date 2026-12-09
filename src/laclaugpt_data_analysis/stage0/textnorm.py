"""Text normalisation and cheap structural features.

The original text is never modified. Normalisation produces a *separate* copy that the matchers use,
because Finnish inflection, Unicode composition and hashtag casing will otherwise defeat every rule.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

_WS = re.compile(r"\s+")
_HASHTAG = re.compile(r"(?<![\w&])#([\w\u00c0-\u024f\u0400-\u04ff]{2,50})")
_MENTION = re.compile(r"(?<![\w&])@([A-Za-z0-9_.]{2,50})")
_URL = re.compile(r"https?://[^\s<>\"']+")

#: Letters that carry meaning in Finnish/Swedish and must survive normalisation.
_NORDIC = "åäöšž"


def normalize(text: str, *, casefold: bool = True) -> str:
    """Return a comparison copy: NFC, collapsed whitespace, optionally casefolded.

    Casefolding is separate from normalisation on purpose: an entity alias may need exact case
    (``#MeToo``) while topic keywords do not.
    """
    decomposed = unicodedata.normalize("NFC", text or "")
    collapsed = _WS.sub(" ", decomposed).strip()
    if not casefold:
        return collapsed
    return unicodedata.normalize("NFC", collapsed.casefold())


def structural_features(text: str) -> dict[str, object]:
    """Hashtags, mentions, URLs, length and a content hash.

    Duplicates are *recorded*, never removed: two identical texts from different source ids are two
    records, and collapsing them would delete a collector's evidence.
    """
    body = text or ""
    hashtags = [f"#{tag}" for tag in _HASHTAG.findall(body)]
    mentions = [f"@{name}" for name in _MENTION.findall(body)]
    urls = _URL.findall(body)
    stripped = _WS.sub(" ", body).strip()
    return {
        "hashtags": hashtags,
        "mentions": mentions,
        "urls": urls,
        "characters": len(stripped),
        "words": len(stripped.split()) if stripped else 0,
        "text_sha256": hashlib.sha256(stripped.encode("utf-8")).hexdigest() if stripped else "",
    }


def has_nordic_letters(text: str) -> bool:
    return any(ch in (text or "").casefold() for ch in _NORDIC)
