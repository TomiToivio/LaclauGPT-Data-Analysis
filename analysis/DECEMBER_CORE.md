# Minimal December analysis core (#905)

Run the existing two phases with an opt-in, compact prompt and JSON contract:

```sh
python analysis/run.py --items synthetic-items.json --workdir data/analysis --phases phase_1,phase_2 --structured-core
```

The existing media steps remain unchanged. Social-semiotic synthesis and discourse interpretation each return readable analysis plus category lists, limitations, prompt hash/version and provisional review status. Categories live in `analysis/core_output.py`; no graph or RDF required. Results use existing step-result SQLite JSON in a separate versioned work directory. Existing prose runs are unaffected. Empty arrays are not proof of absence. Technical schema validation is not scientific validation.

This is a canary integration in the existing analysis/run.py path, not proof of MongoDB, distributed worker or EP24 deployment compatibility. Agents must validate actual host entry points, preserve original inputs, map fields to existing private visualization outputs and avoid overwriting legacy records. Test text, image, video, missing modes, invalid responses and resume before promotion. Use approved local-only EP24 inference; AI26 providers as authorized. No public release or Zenodo actions.

Edited collaboratively by Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
