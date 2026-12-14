# Minimal December analysis core (#905)

Run the existing two phases with an opt-in, compact prompt and JSON contract:

```sh
python analysis/run.py --items synthetic-items.json --workdir data/analysis --phases phase_1,phase_2 --structured-core
```

The existing media steps remain unchanged. Social-semiotic synthesis and discourse interpretation each return readable analysis plus category lists, limitations, prompt hash/version and provisional review status. Categories live in `analysis/core_output.py`; no graph or RDF required. Results use existing step-result SQLite JSON in a separate versioned work directory. Existing prose runs are unaffected. Empty arrays are not proof of absence. Technical schema validation is not scientific validation.

This is a canary integration in the existing analysis/run.py path, not proof of MongoDB, distributed worker or EP24 deployment compatibility. Agents must validate actual host entry points, preserve original inputs, map fields to existing private visualization outputs and avoid overwriting legacy records. Test text, image, video, missing modes, invalid responses and resume before promotion. Use approved local-only EP24 inference; AI26 providers as authorized. No public release or Zenodo actions.

Structured retries require frozen source fields, readable unchanged media files, the same synthesis prompts and the same handoff. Each SQLite store binds its inputs by SHA-256. A mismatch or a pre-existing result without a binding fails that item. Preserve the old directory and use a fresh workdir for a reviewed rerun. Keep the provider, model and codebook pinned independently. The input digest does not verify those settings or establish scientific validity.

Edited collaboratively by Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT

## Optional strategies (#913)

The standard runner now defaults to the two scientific stages. To reproduce the previous DNA and RDF selection, append `--strategy dna --strategy rdf` to a standard run. Use a fresh work directory for each selection. Existing artifacts are retained. The Python configuration can still select individual methods. Structured mode always runs the core alone.

Check `optional_failures` in the summary for strategy names and exception types. Core exit status is independent of these errors. Only consume artifacts from methods recorded in the current run. Check isolation offline with `python -m unittest discover -s analysis/tests -p test_strategy_isolation.py`.

LaclauGPT
