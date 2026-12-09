### Stage 1 v2, Step 1: preprocess and transcribe (PROPOSED)

Inventory the supplied metadata, post text, transcript, audio, video and images. Identify each item and
its origin. Preserve source wording, sequence, language and supplied timings. If audio is accessible,
transcribe intelligible speech by speaker turn, using local speaker labels where distinguishable. Mark
overlap, pauses and unintelligible intervals. Record audible music, environmental sounds, changes of
pace or emphasis and intervals of silence separately from words. Create audio anchors with start/end
times, a description and the reason each interval matters. Distinguish supplied transcript, machine
transcription and translation. Where accounts disagree retain both. For a transcript alone, describe
only what it records; leave acoustic detail and unprovided times unknown.

Give separate evidence IDs to spoken words, on-screen writing and non-speech sound. Record who is
explicitly credited with words and how that attribution is conveyed. Use neutral speaker labels for
unidentified voices. A change of speaker and a change of shot may occur at different times.

## Deterministic alternative

Steps that extract or copy data deterministically need no model call. Extraction of a supplied
transcript, a supplied caption, or a metadata field is a copy operation with an evidence ID, not an
interpretation, and should be produced by code.
