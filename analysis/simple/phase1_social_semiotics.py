"""
Phase 1 — multimodal social semiotics.

Reads one source (text, and optionally an image or video URL) and describes what it
does with meaning: which modes carry the message, what is made salient, what
participants and settings are shown, what the image or video adds that the words do
not.

Grounding, in the three approved sources (see METHODOLOGY.md there):
  - modes and affordances: Kress, Multimodality (2010)
  - representation, salience, framing: van Leeuwen, Introducing Social Semiotics (2005)
  - the political reading is *not* done here: Moreno Barreneche (2023) belongs to phase 2

One boundary, and it is deliberate: this phase describes, it does not judge. It never
says whether something is populism, left or right. Phase 2 does the politics.
"""

from . import llm

PROMPT = """You are a social semiotician describing a source, not judging it.

Describe what the source does with meaning, in this order:
1. modes — which semiotic modes carry meaning here (written language, speech, image,
   layout, typography, colour, gesture, sound, editing)?
2. participants — who or what is represented, and how (person, group, institution,
   object, abstract noun)?
3. setting — where and when this is staged, and what that setting implies.
4. salience — what the composition makes most important, and by what means (size,
   placement, colour, contrast, focus, repetition).
5. framing and address — how the viewer is positioned, and what is included or cut off.
6. modality — how real, authoritative or staged the source presents itself as.
7. what the visual or audio carries that the words do not.

Rules:
- Describe what is there. If a quality is absent, say it is absent; do not supply it.
- Quote the source when you name a feature, so a reader can check you.
- Do not evaluate, do not take sides, do not name a political position or ideology.
- Do not decide whether this is populism, and do not classify the author or audience.

Return JSON with exactly these keys:
{"modes": [..], "participants": [..], "setting": "..", "salience": [..],
 "framing": "..", "modality": "..", "beyond_words": "..", "evidence": [..]}"""


def analyse(record, ask=llm.ask):
    """Describe one record. ``record`` needs ``id`` and ``text``; media URLs optional."""
    user = []
    user.append("Source id: " + str(record.get("id", "")))
    if record.get("title"):
        user.append("Title: " + record["title"])
    if record.get("image_url"):
        user.append("Image URL: " + record["image_url"])
    if record.get("video_url"):
        user.append("Video URL: " + record["video_url"])
    user.append("Text:\n" + record.get("text", ""))
    return llm.parse_json(ask(PROMPT, "\n".join(user)))
