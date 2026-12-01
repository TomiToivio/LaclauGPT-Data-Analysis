# Page-cited verification of the phase 1 sources

[METHODOLOGY.md](METHODOLOGY.md) is the governing statement of this phase's method: the three approved
sources, their chapter-level mapping to steps 2–4, and the proposed system prompts. This file is the
companion to it, and it does one job METHODOLOGY.md does not: it pins each load-bearing concept to a page
in the copy of the book that is actually on disk, so a reader can check a claim instead of trusting a
chapter range.

**Page numbers here are PDF pages of the files in `Sources/`, not the publisher's printed page numbers.**
Quotations are short and are given to fix terminology; no book text is reproduced.

Nothing in this file activates a prompt. The prompts proposed in METHODOLOGY.md are reviewed before they
replace the ones in `step_2_multimodal_analysis.py`, `step_3_video_analysis.py` and
`step_4_social_semiotics.py`, as that file's acceptance criteria require.

## 1. Kress 2010 — mode, motivation, interest, design

Kress, G. (2010). *Multimodality: A Social Semiotic Approach to Contemporary Communication*. London:
Routledge.

| Concept | Where | What it commits us to |
| --- | --- | --- |
| Mode | p. 98: "Mode is a socially shaped and culturally given semiotic resource for making meaning" | Image, writing, layout, speech, moving image and soundtrack are separate resources, not one channel with pictures |
| Affordance | p. 103 | Each mode has potentials *and* limits; the analysis says what a mode can and cannot do here |
| Motivation | p. 84: "all signs are motivated conjunctions of form and meaning" | Ask why this form for this meaning; do not decode a fixed code, and do not import Peirce's iconic/indexical/symbolic split |
| Interest and partiality | p. 81 (signs are shaped by the maker's interest in a specific environment); p. 89 (every representation selects criterial features and drops others) | Describe what is selected and what is left out; never report the analyst's inference as the maker's intention |
| Design | pp. 25, 42 | A post is a designed articulation of available resources, not a deviation from a genre norm |

Step 2 and step 3 depend on the mode/affordance pair: without it, a video is a transcript with pictures, and
a keyframe is expected to carry sequence and sound it cannot carry.

## 2. van Leeuwen 2005 — resources, dimensions, modality

van Leeuwen, T. (2005). *Introducing Social Semiotics*. London: Routledge.

| Concept | Where | What it commits us to |
| --- | --- | --- |
| Semiotics as enquiry | p. 14: "it is a form of enquiry. It does not offer ready-made answers" | The output states findings and limits; it does not deliver a verdict |
| Resource, not sign | p. 16: semiotic resources are "the actions and artefacts we use to communicate" | Describe resources and their use, not the "meaning" of an image |
| Semiotic potential | p. 17: a theoretical potential (all past and possible uses) versus an actual potential (uses users know and consider relevant) | Every meaning claim is about a potential, hedged by context |
| Modality | p. 173: "the social semiotic approach to the question of truth"; the question is "As how true is it represented?" | Describe a post as *claiming* something; never repeat the claim as fact |
| Composition and salience | p. 211 (visual weight from relative size, focus, tonal and colour contrast) | Salience is a checkable observation, which is why it belongs in a description |
| Information value | pp. 215, 223–224 (given/new; ideal/real; centre/margin; front/back) | Placement is evidence, not decoration |
| Rhythm | p. 194 (composition in time; "the 'life-blood' of semiotics") | A video is analysed in time, not as a set of stills |
| Information linking | p. 232 | How modes elaborate or extend one another, rather than being listed side by side |
| Dialogue | p. 261 | Interactional address is part of the meaning, not an aside |
| Discourse / genre / style | pp. 106, 130, 152 | The what / the how / the manner — named as dimensions, not filled with a political verdict |

## 3. Moreno Barreneche 2023 — the political field and its units

Moreno Barreneche, S. (2023). *The Social Semiotics of Populism*. London: Bloomsbury Academic.

| Concept | Where | What it commits us to |
| --- | --- | --- |
| The political as a semiotic field | p. 72 | The political sphere exists through the production and circulation of discourses; it is analysable as meaning |
| Contest over meaning | p. 74, drawing on Mouffe's *politics* / *the political* | Describe what an item claims and disputes; do not decide who is right |
| Figurativization | p. 91 | Collective identities are made concrete in context-specific figures, not carried by abstract labels |
| "The people" as a semantic unit | p. 91: a unit "enacted and filled with specific contents depending on the context" | Report that a collective is invoked, and how this item fills it; never infer a policy position or camp from the term |
| Boundary of populist discourse | p. 107: "an appeal to the people is a necessary but not a sufficient condition for populism" | See the deviation below: we do not adopt this as a classifier |

### Documented deviation: we do not use the book as a populism classifier

Moreno Barreneche polices a boundary. He requires an explicit axiologised antagonist, and reads a speech
that names *el pueblo* without one as **not** populist (p. 107).

By the position agreed by Tomi Toivio and Emilia Palonen, this project treats Laclau's theory of populism as
a **general theory of the political**: the logic of equivalence and difference is analysed in all political
material, whether or not anyone would call the material populist. We therefore never ask "is this populism?"
and never gate analysis on the answer.

This is a deliberate divergence from the source, recorded here so that no future reader "corrects" the
pipeline by adding a populism classifier on the book's authority. Its consequences:

1. Phase 1 does not label anything populist or non-populist, and no phase 1 model or store field holds a
   populism verdict.
2. Phase 2 applies the Laclauian apparatus to all political material, not to a subset that passed a test.
3. Where the book's boundary work is cited, it is cited as one position in the literature, not as the method
   of this project.

Methodological restraint still applies in full: p. 107's warning that left/right or popular content is not by
itself proof of populism is honoured by *not classifying at all*, which is stronger than classifying
cautiously.

## 4. What each step may and may not do

| Step | Takes | Refuses |
| --- | --- | --- |
| 1 — preprocess | Provenance of text, transcript, keyframe and available modalities | Any interpretation; any invented transcript |
| 2 — keyframe/image | Mode and affordance (Kress 2010: 98, 103); motivated choice (84); selection and absence (89); composition, salience, information value (van Leeuwen 2005: 211, 215); represented modality (173) | Reading intentions; decoding a fixed code; naming "the meaning"; any populism or ideology label |
| 3 — video | Rhythm and sequence (van Leeuwen 2005: 194); address and dialogue (261); mode affordances of the moving image (Kress 2010: 98) | Describing what is not accessible: sound from visuals, motion from one still, off-screen events |
| 4 — integrated analysis | Discourse/genre/style as the what/how/manner (van Leeuwen 2005: 106, 130, 152); interest and partiality (Kress 2010: 81, 89); politics as contest over meaning (Moreno Barreneche 2023: 72, 74); "the people" as an underdetermined unit (91) | Chains of equivalence, nodal points, empty signifiers, antagonism analysis, ideology or populism classification — phase 2 |
| 5 — postprocess | Only what step 4 recorded, with its uncertainty | New interpretation; any field encoding a populism verdict; guessing a position from a collective subject |

## 5. How the sources reach the prompts

The proposed prompt wording is in [METHODOLOGY.md](METHODOLOGY.md). `analysis/phase_1/tools/prompt_audit.py`
checks the active prompts against that approved methodology, and a prompt's identity is its digest, so a
result can be traced to the exact wording that produced it. Older results generated with earlier prompts are
not results of this methodology and must not be presented as such.
