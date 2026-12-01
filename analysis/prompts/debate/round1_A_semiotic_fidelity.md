# Captioning Is Not Description

## 1. What is actually being asked

**step 2, `5ab4dc6d1f86`, 312 characters.** "the people or groups visible and how they are shown, the setting, any text in the image, and the actions or events depicted" — participants, setting, inscription, action. Kress (chs. 6–8) asks for design, framing, arrangement, orchestration; van Leeuwen (chs. 9–12) for composition (information value, salience, framing) and information linking. None of those words, or an equivalent, occurs. The only gesture to interpersonal meaning is "how they are shown": four words carrying gaze, distance, angle, colour and typography, none of them named. "Any text in the image" asks whether writing exists, not what it does.

**step 3, `0177a1cc6f75`, 287 characters.** "who appears and how they are shown, the setting, any spoken or written words you can identify, and the sequence of events." A plot summary: rhythm, tempo, transitions, editing and camera movement are absent, and so is sound other than speech — music and voice quality appear in no form. "The sequence of events" records narrative order, not roles, goals or obstacles.

**step 4, `7a91191a6704`, 727 characters.** Its most specific instruction is "which oppositions, metaphors, images and value-laden words do the work." None of that is a category from the three books: "metaphors" is in no chapter of the map; "oppositions" and "value-laden words" reduce axiologisation to lexis and lose who evaluates whom. "Genre, format, visual style if any" names genre and style without function. Absent entirely: modality as claimed credibility, recontextualisation (which participants, actions, settings are selected, omitted, added), enunciation (I/we/you/they, voice, addressee), boundaries and inclusion/exclusion, claims to represent the whole, leader self-presentation. "How they are positioned" is the nearest thing to a subject position, and it is four words.

## 2. Why this is a measurement failure, not a style quibble

Each output is one string — step 2 returns `{"description": …}`, step 4 `{"analysis": …}` — and step 5 splits it on whatever headings the model invented, because the prompt prescribes none. The variables are per-item artefacts: no reader can tell whether a category is missing because the item lacked it or the model never named it. That is not a coding scheme; it is N free essays.

Phase 2 "never sees media" and receives "the stored phase-1 record with the source text," so for a keyframe or clip, every meaning not written into step 2/3 prose is lost for good. Absence is also unmarked: methodology requires "describe what each mode makes available and what cannot be known," while step 2 says only "Describe only what is visible." A clip with no music and a captioner who did not listen produce identical records — yet phase 2 §12 asks for "missing modalities."

`test_phase_1_no_populism_gate` also asserts the three prompts are identical across populist, anti-populist and technocratic items. It passes because the prompt is silent about every concept in the sources, not because it applies them evenly. Uniformity by omission is not universal application.

## 3. Three highest-value additions

**A — step 2**, after "any text in the image": *"Describe the composition: what is salient and why (size, colour, contrast, placement, focus), the framing and camera distance or angle, and what the arrangement relates to what. Say how writing and image relate — whether they elaborate, extend or contradict each other. Name the modes present and any mode that is absent or inaccessible."*

**B — step 3**, replacing "the sequence of events": *"the sequence of events; rhythm, tempo, cuts and transitions; camera framing and movement; gesture and facial expression; and music, voice quality or other sound if accessible. Say how the modes relate: whether image, speech, writing and sound reinforce, extend, contradict or qualify one another, and which mode carries which meaning. Never infer sound from visuals."*

**C — step 4**, replacing "which oppositions, metaphors, images and value-laden words do the work": *"who speaks and to whom (I/we/you/they), which collective is invoked and which addressee constructed; how groups are named and evaluated, including which qualities are attributed to whom; where the boundary between 'us' and 'them' is drawn, and whether the item claims to speak for a whole; narrative roles — who is subject, opponent or helper — with goals and obstacles, only where evidenced; how the item claims credibility (assertion, hedging, citation, visual realism); and how the modes relate to each other."*

## 4. The strongest objection

A captioner that names no theory cannot project one. Writing "figurativisation" and "leader self-presentation" into the prompt invites the model to find a leader and a people/elite frontier in a ministry tax memo — precisely what METHODOLOGY forbids — and the 1,573-character candidate stacks twenty concepts into a breath.

Partly right. But the minimal prompt does not escape priming; it selects a different frame, the incident report: entities, actions, sequence, inscription. The guard against projection is not silence but explicit absence-marking, which the candidate wording has ("mark relevant absent or ambiguous features"; "without inventing a narrative structure") and the active prompts lack. A concept the model must report only when evidenced is auditable; a concept it was never asked about is invisible either way. Adopting it also breaks comparability with existing results — a versioned re-run, not a refactor — and for text-only AI26 items A and B buy nothing; C carries the value. The choice is not theory-laden versus neutral description, but between an instrument with named variables and one without.
