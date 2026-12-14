# Private source view for the two scientific phases

Use this opt-in adapter from the repository root with `PYTHONPATH=src:.` and pandas installed. The [shared profile](https://github.com/TomiToivio/LaclauGPT/blob/issue-293-ontology/docs/ontology/SOURCE_PROFILE.md) defines the fields and evidence rules.

```python
import pandas as pd
from laclaugpt_data_analysis.ontology import convert_ep24, project, enrich, from_ner, attach_core

# Run only inside the authorized private environment. Preserve leading zeros.
frame = pd.read_csv(authorized_path, dtype=str, keep_default_na=False)
converted = convert_ep24(frame)
pd.testing.assert_frame_equal(converted.drop(columns="lg_source_v1"), frame)

# For an incoming social post, keep the parent document and source identity.
view = project(document)
view = enrich(view, [from_ner(m) for m in stage0.mentions], registry=registry, entities=cache)
# After local review, use #866 Mention objects with approved identities.
view = enrich(view, reviewed_mentions, registry=registry, entities=cache)
# Match results by source ID and frozen run before attaching.
view = attach_core(view, multimodality=phase_one_result, discourse_theory=phase_two_result)
```

Use the December structured results from the repository runner. The adapter does not invoke models. Keep the parent record, evidence locators, source restrictions, input hash, model and codebook versions with the view. Original offsets must address the same untrimmed text. Missing evidence remains missing. Do not treat opaque historical cells as validated #866 mentions. For legacy data, use the new column as the view and keep all input columns. Regenerate from the original on rerun. Do not flatten nested objects into CSV strings for reimport.

For a separate public catalogue refresh only, call `public_wikidata.fetch_public_batch(public_registry)` with up to 50 reviewed QIDs. Each local ID maps to an entry with `approved_public` true, `version`, `schema_type` and `qid`. Supply the required language codes. Keep versioned snapshots and retain previous entries on partial responses. Never construct API batches from research rows. Replay reads the local cache only. Use existing resolver review and backup procedures. Native labels are hints. Preserve ambiguous matches, and verify people against an approved roster or corroborated public role.

With both repositories checked out as siblings, run `python -m pytest tests/test_ontology_view.py` to include cross-repository JSON Schema checks.

Edited collaboratively by Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

AI (愛) - Don't Collapse The Wave Function!
