"""Offline translation assist for Stage 0 (#313).

Stage 0 is cheap, deterministic and local. This module adds a *glossary* translation aid: a
researcher-approved list of multilingual surface forms mapped to a target-language gloss, applied to
a separate comparison copy of the text. It never contacts a network service, so material that may not
leave the host — EP24 by the project's own isolation rule — cannot leak through a translation call by
configuration mistake.

Three structural rules, and why:

* **The original is never replaced.** Evidence offsets, quotes and the source wording stay exactly as
  collected. The gloss is a derived field, named as a derivation, and a record whose text was glossed
  still carries the original in the store.
* **A gloss is not a translation.** Unknown terms stay untranslated and the coverage is recorded.
  A downstream consumer must be able to see that 40 % of the text had no gloss, instead of reading a
  half-English paragraph as a faithful rendering.
* **No glossary for the language, no gloss.** A language the glossary does not cover returns status
  ``no_glossary`` rather than passing the source text through as if it were the target language.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Mapping

MODE_OFF = "off"
MODE_GLOSSARY = "glossary"

STATUS_OFF = "off"
STATUS_GLOSSED = "glossary"
STATUS_NO_GLOSSARY = "no_glossary"

_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True)
class TranslationConfig:
    """The policy a glossary translation runs under."""

    mode: str = MODE_OFF
    target_language: str = "en"
    #: ``{source_language: {surface_term: target_gloss}}``. Terms match case-folded on word
    #: boundaries; longer terms win so "European Parliament" is not glossed as "European" + "Parliament".
    glossary: Mapping[str, Mapping[str, str]] = field(default_factory=dict)

    def enabled(self) -> bool:
        return self.mode == MODE_GLOSSARY and bool(self.glossary)

    @classmethod
    def from_config(cls, config: Mapping[str, object] | None) -> "TranslationConfig":
        if not config:
            return cls()
        glossary = config.get("glossary") or {}
        normalised: dict[str, dict[str, str]] = {}
        if isinstance(glossary, Mapping):
            for language, entries in glossary.items():
                if isinstance(entries, Mapping):
                    normalised[str(language)] = {
                        str(term): str(gloss) for term, gloss in entries.items()
                    }
        return cls(
            mode=str(config.get("mode") or MODE_OFF),
            target_language=str(config.get("target_language") or "en"),
            glossary=normalised,
        )


@dataclass(frozen=True)
class TranslationOutcome:
    status: str
    target_language: str
    gloss: str = ""
    matched_terms: tuple[str, ...] = ()
    tokens_total: int = 0
    tokens_glossed: int = 0

    @property
    def coverage(self) -> float:
        return (self.tokens_glossed / self.tokens_total) if self.tokens_total else 0.0


class GlossaryTranslator:
    """Applies a per-language glossary to a comparison copy of the text."""

    def __init__(self, config: TranslationConfig) -> None:
        self.config = config
        self._compiled: dict[str, list[tuple[re.Pattern[str], str, str]]] = {}
        for language, entries in config.glossary.items():
            compiled = []
            for term, gloss in entries.items():
                cleaned = term.strip()
                if not cleaned:
                    continue
                compiled.append(
                    (
                        re.compile(
                            r"(?<!\w)" + re.escape(cleaned) + r"(?!\w)", re.IGNORECASE | re.UNICODE
                        ),
                        cleaned,
                        gloss.strip(),
                    )
                )
            # Longest surface form first: "EU institution" before "EU".
            compiled.sort(key=lambda row: len(row[1]), reverse=True)
            self._compiled[language.casefold()] = compiled

    def handles(self, language: str) -> bool:
        return language.casefold() in self._compiled

    def translate(self, text: str, language: str) -> TranslationOutcome:
        if not self.config.enabled():
            return TranslationOutcome(
                status=STATUS_OFF, target_language=self.config.target_language
            )
        if not language or language.casefold() == self.config.target_language.casefold():
            return TranslationOutcome(
                status=STATUS_NO_GLOSSARY, target_language=self.config.target_language
            )
        entries = self._compiled.get(language.casefold())
        if not entries:
            return TranslationOutcome(
                status=STATUS_NO_GLOSSARY, target_language=self.config.target_language
            )

        gloss = text
        matched: list[str] = []
        glossed = 0
        for pattern, term, replacement in entries:

            def _sub(
                match: re.Match[str], _replacement: str = replacement, _term: str = term
            ) -> str:
                nonlocal glossed
                matched.append(_term)
                glossed += len(_WORD.findall(match.group(0)))
                return _replacement

            gloss = pattern.sub(_sub, gloss)

        total = len(_WORD.findall(text))
        return TranslationOutcome(
            status=STATUS_GLOSSED,
            target_language=self.config.target_language,
            gloss=gloss,
            matched_terms=tuple(dict.fromkeys(matched)),
            tokens_total=total,
            tokens_glossed=min(glossed, total),
        )


def build_translator(config: TranslationConfig | None) -> GlossaryTranslator | None:
    """``None`` means "no translation step at all" — the default, and the only honest one."""
    if config is None or not config.enabled():
        return None
    return GlossaryTranslator(config)


def gloss_terms(entries: Iterable[tuple[str, str]], language: str) -> dict[str, str]:
    """Small helper for tests and config builders: pair (surface, gloss) rows into a glossary entry."""
    return {str(surface): str(gloss) for surface, gloss in entries}
