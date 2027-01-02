"""Private, additive source views for #866 / LaclauGPT #293. No I/O or inference."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import date, datetime
from math import isfinite
from urllib.parse import urlsplit

from .ai26_items import VALID_TAGS
from .ep24_compat import Mention

VERSION = "lg-source/1"
NER = {
    "PER": "Person",
    "PERSON": "Person",
    "ORG": "Organization",
    "GPE": "Place",
    "LOC": "Place",
    "FAC": "Place",
    "EVENT": "Event",
    "PRODUCT": "Product",
    "WORK_OF_ART": "CreativeWork",
    "LAW": "Legislation",
    "LANGUAGE": "Language",
}
MEDIA = {"video": "VideoObject", "image": "ImageObject", "audio": "AudioObject"}
LEGACY = {
    "observations": {"summary_analysis", "whisper_transcript", "whisper_translated", "frames"},
    "mentions": {"entity", "entities", "new_entity", "spacy_entities"},
    "topics": {"topic", "topics", "themes", "political_themes", "new_theme"},
    "sentiment": {"positive", "neutral", "negative", "sentiment", "sentiments"},
    "interpretations": {"us", "them"},
    "classifiers": set(),
}


def _group(key):
    if re.fullmatch(r"(?:ocr|frame)_\d+", key):
        return "observations"
    if key.startswith("formula_of_populism_"):
        return "interpretations"
    if key.startswith(("lda_", "manifestoberta_")):
        return "classifiers"
    return next((k for k, names in LEGACY.items() if key in names), None)


def _url(value):
    try:
        parts = urlsplit(value)
        return bool(parts.scheme in ("http", "https") and parts.hostname and not parts.username)
    except ValueError:
        return False


def _date(value):
    try:
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        if "T" in value or " " in value:
            return datetime.fromisoformat(value).isoformat()
    except ValueError:
        pass
    return None


def _text(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value
    if isinstance(value, float) and isfinite(value) and value.is_integer() and abs(value) < 2**53:
        return str(int(value))
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return ""


def _posting(row, kind):
    content, source = row.get("content"), row.get("source")
    content = content if isinstance(content, dict) else {}
    source = source if isinstance(source, dict) else {}

    def first(*keys):
        """Return the first non-empty value from a list of possible keys."""
        return next((v for k in keys if (v := _text(row.get(k.casefold())))), "")

    language = (
        first("original_language", "language", "whisper_language")
        or _text(source.get("language"))
        or _text(content.get("language"))
    )
    url = first("source_url", "url", "webVideoUrl")
    values = {
        "identifier": first("source_id", "video_id", "videoId", "post_id"),
        "url": url if _url(url) else None,
        "headline": first("source_title", "title") or _text(content.get("title")),
        "text": first("source_text", "text", "caption") or _text(content.get("text")),
        "inLanguage": language,
        "datePublished": _date(
            first("datePublished", "published_at", "source_date", "createTimeISO")
            or _text(source.get("created_at"))
        ),
    }
    post = {
        "@context": "https://schema.org",
        "@type": kind,
        **{k: v for k, v in values.items() if v},
    }
    platform = first("platform") or _text(source.get("platform"))
    if platform:
        post["isPartOf"] = {"@type": "WebSite", "name": platform}
    # A handle by itself establishes neither personhood nor an organisation.
    author = first("source_author_name", "author_name") or _text(source.get("author_fullname"))
    author_type = first("author_type")
    if author and author_type in {"Person", "Organization"}:
        post["author"] = {"@type": author_type, "name": author}
    for key, action in (
        ("likeCount", "LikeAction"),
        ("commentCount", "CommentAction"),
        ("shareCount", "ShareAction"),
        ("viewCount", "WatchAction"),
    ):
        count = first(key)
        if count.isdecimal():
            post.setdefault("interactionStatistic", []).append(
                {
                    "@type": "InteractionCounter",
                    "interactionType": {"@type": action},
                    "userInteractionCount": int(count),
                }
            )
    for ref in content.get("media_references") or []:
        if not isinstance(ref, dict):
            continue
        media = _text(ref.get("kind") or ref.get("media_type")).split("/")[0].lower()
        link = _text(ref.get("url"))
        if media in MEDIA:
            obj = {"@type": MEDIA[media]}
            if _url(link):
                obj["contentUrl"] = link
            post.setdefault(media, []).append(obj)
    if first("video_id", "videoId", "video_filename", "allas_filename", "video_url"):
        video = {"@type": "VideoObject"}
        if _url(first("video_url")):
            video["contentUrl"] = first("video_url")
        duration = first("video_duration", "videoDuration")
        if (
            not duration
            and isinstance(row.get("video_duration"), float)
            and isfinite(row["video_duration"])
        ):
            duration = str(row["video_duration"])
        if re.fullmatch(r"\d+(?:\.\d+)?", duration):
            video["duration"] = f"PT{duration}S"
        if first("whisper_transcript"):
            video["transcript"] = first("whisper_transcript")
        if not post.get("video"):
            post["video"] = [video]
    return post


def project(row, *, source_kind="SocialMediaPosting", ep24=False):
    """Project a private source. Keep the original row/document alongside this view."""
    if source_kind not in {
        "SocialMediaPosting",
        "Article",
        "CreativeWork",
        "DiscussionForumPosting",
    }:
        raise ValueError("unsupported Schema.org source type")
    row = {str(k).casefold(): v for k, v in row.items()}
    post = _posting(row, source_kind)
    source = row.get("source") if isinstance(row.get("source"), dict) else {}
    provenance = {
        k: _text(row[k])
        for k in (
            "project_id",
            "source_project",
            "new_id",
            "source_recording",
            "recording_date",
            "recording_datetime",
            "source_added_date",
            "country",
            "scrapedcountry",
            "allas_filename",
            "source_type",
            "source_author_name",
            "author_name",
        )
        if _text(row.get(k))
    }
    for key in ("collected_at", "author_fullname", "country", "source_type"):
        if _text(source.get(key)):
            provenance["source." + key] = _text(source[key])
    tags = row.get("tags", [])
    if isinstance(tags, str):
        tags = [s.strip() for s in tags.split(",")]
    selected = set(tags) if isinstance(tags, (list, tuple, set)) else set()
    language = post.get("inLanguage", "").lower().replace("_", "-").split("-")[0]
    if language in {"fi", "hu"}:
        selected.add(language.upper())
    if ep24 or selected.intersection({"FI", "HU"}):
        selected.add("EU")
    groups = {k: {} for k in LEGACY}
    for key, value in row.items():
        group = _group(key)
        if group and value is not None and not (isinstance(value, str) and not value.strip()):
            groups[group][key] = deepcopy(value)
    return {
        "version": VERSION,
        "access": "private",
        "schema": post,
        "provenance": provenance,
        "account": _text(row.get("author_username"))
        or _text(row.get("authoruniqueid"))
        or _text(row.get("source_author_username"))
        or _text(source.get("author"))
        or None,
        "tags": [t for t in VALID_TAGS if t in selected],
        "context": [],
        "legacy": groups,
        "multimodality": None,
        "discourse_theory": None,
    }


def convert_ep24(frame):
    """Preserve index, column order, dtypes and missing values in the original columns."""
    import pandas as pd

    if not frame.columns.is_unique or len({str(c).casefold() for c in frame}) != len(frame.columns):
        raise ValueError("ambiguous column names")
    if "lg_source_v1" in frame:
        raise ValueError("projection already present")

    def clean(x):
        if pd.api.types.is_scalar(x) and pd.isna(x):
            return None
        if isinstance(x, float) and not isfinite(x):
            return None
        return x

    result = frame.copy()
    result["lg_source_v1"] = [
        project({k: clean(v) for k, v in zip(frame.columns, values, strict=True)}, ep24=True)
        for values in frame.itertuples(index=False, name=None)
    ]
    return result


def enrich(view, mentions, *, registry, entities):
    """Join reviewed public registry entries to cached wbgetentities responses locally."""
    out = deepcopy(view)
    text = view["schema"].get("text", "")
    out["context"] = []
    for raw in mentions:
        mention = Mention.model_validate(raw)
        a, b = mention.span.start, mention.span.end
        if b > len(text) or not mention.surface or text[a:b] != mention.surface:
            raise ValueError("mention outside original source text")
        label = mention.native_label
        hint = NER.get(label)
        entry = registry.get(mention.canonical_id) if mention.resolution == "resolved" else None
        item = {"mention": mention.model_dump(mode="json"), "schema_hint": hint, "wikidata": None}
        out["context"].append(item)
        if not entry or entry.get("approved_public") is not True or not entry.get("version"):
            continue
        if mention.privacy_class == "anonymous" or not entry.get("schema_type"):
            continue
        if hint and hint != entry["schema_type"]:
            continue
        if (
            hint == "Person"
            or entry.get("schema_type") == "Person"
            or mention.type_id.lower() == "person"
        ):
            if mention.privacy_class != "public_figure" or not mention.identity_basis:
                continue
        qid = entry.get("qid")
        if not isinstance(qid, str) or not re.fullmatch(r"Q[1-9]\d*", qid):
            continue
        entity = entities.get(qid, {})
        if entity.get("id") != qid or not entity.get("lastrevid") or "missing" in entity:
            continue
        item["wikidata"] = {
            "qid": qid,
            "revision": entity["lastrevid"],
            "registry_version": entry["version"],
            "labels": deepcopy(entity.get("labels", {})),
            "aliases": deepcopy(entity.get("aliases", {})),
            "descriptions": deepcopy(entity.get("descriptions", {})),
            "claims": {
                p: deepcopy(v)
                for p, v in entity.get("claims", {}).items()
                if p in {"P31", "P279", "P17", "P39", "P102", "P361", "P463"}
            },
        }
    return out


def attach_core(view, *, multimodality, discourse_theory=None):
    """Validate existing #905 results in the repository runner, without reinterpreting legacy data."""
    from hashlib import sha256

    from analysis.core_output import VERSION as core_version
    from analysis.core_output import parse_output, system_prompt

    out = deepcopy(view)
    for phase, result in (("multimodality", multimodality), ("discourse_theory", discourse_theory)):
        if result is None and phase == "discourse_theory":
            out[phase] = None
            continue
        if not isinstance(result, dict) or result.get("schema_version") != core_version:
            raise ValueError("incompatible core version")
        extra = (
            {"language", "analysis_language"} if phase == "multimodality" else {"evidence_modes"}
        )
        if (
            set(result) - extra
            != {
                "schema_version",
                "prompt_version",
                "review_status",
                "prompt_sha256",
                "analysis",
                "structured",
            }
            or result["prompt_version"] != core_version
            or result["review_status"] != "provisional"
            or result["prompt_sha256"] != sha256(system_prompt(phase).encode()).hexdigest()
            or not isinstance(result["structured"], dict)
            or "analysis" in result["structured"]
        ):
            raise ValueError("unexpected core envelope")
        parse_output(phase, json.dumps({**result["structured"], "analysis": result["analysis"]}))
        out[phase] = deepcopy(result)
    return out


def from_ner(record):
    """Adapt Stage 0 MentionRecord. Alias hits are candidates until reviewed."""
    label = record.native_label or ""
    candidates = list(record.alternatives)
    if record.canonical_id:
        candidates.append((record.canonical_id, record.score))
    return Mention(
        surface=record.surface,
        span={"start": record.start, "end": record.end},
        native_label=label,
        type_id=NER.get(label, "unknown").lower(),
        type_source="spacy_label" if label else "alias_registry",
        resolution="ambiguous" if len(candidates) > 1 else "abstained",
        candidates=[
            {
                "canonical_id": key,
                "score": score,
                "method": "spacy_alias" if label else "registry_exact",
            }
            for key, score in candidates
        ],
        privacy_class="anonymous" if label in {"PER", "PERSON"} else None,
    )
