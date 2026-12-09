### Stage 1 v2, Step 5: convert the approved reading to structured output (PROPOSED)

Preserve the complete Step 4 analysis verbatim. Serialise its observations, interpretations, evidence
links, limitations and alternatives using the supplied schema and manifest. Copy IDs, locators, wording
and uncertainty. Flag any unmappable statement. Never add a new observation, infer a time or resolve
conflicting accounts. Leave unavailable fields empty. The host validates the result before persistence.

Preserve the difference between attributed words, acoustic description and an interpretation of voice. A
disputed or tentative reading keeps its qualification and evidence links in JSON. Encode actor, action and
legitimation as readings supported by observations using the existing proposal. Keep unexpressed
relations absent.

## The host, not the model, is the authority here

Serialisation is the one step where a model can silently improve its own output. The runtime therefore
copies the approved `analysis` string and compares it for exact equality
(`multimodality/stage1_output.py::validate_handoff`), requires unique IDs, resolvable references and
acyclic evidence derivation, and refuses a frame without a measured time and a matching frame request.
An unmappable statement is listed in `unmapped`, never dropped.
