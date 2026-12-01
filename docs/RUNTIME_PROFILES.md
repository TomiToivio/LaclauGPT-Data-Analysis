# Runtime profiles: Laskin (default), CSC Roihu, Localhost (#642)

One pipeline, three places to run it. The steps are the same code; the profile decides where and
with which models. This page is the matrix the issue asks for, plus the commands that select a
profile.

## The matrix

| | **Laskin** (default) | **CSC Roihu** | **Localhost** |
|---|---|---|---|
| purpose | production, 24/7 | multimodal / HPC | manual development |
| capabilities | text | text + frame + video | text |
| video/frame steps | **refused** | **only here** | **refused** |
| cloud models | no | yes (vLLM) | yes (Ollama Cloud) |
| always on | yes | no | no |
| `step0` relevance gate | `d3:4b` | env-provided | `clef:27b-cloud` |
| summary / laclau / dna | `gemma4:12b` | env-provided | `gemma4:31b-cloud` |
| local-only model | — | — | `gemma4:e4b` (explicit lightweight tasks only) |

Roihu's model names are **deployment configuration**, not code: the profile requires
`LACLAUGPT_ROIHU_TEXT_MODEL` and `LACLAUGPT_ROIHU_VIDEO_MODEL` and refuses to guess either.

## Selecting a profile

Resolution order, first match wins:

1. an explicit argument (`resolve_profile("localhost")`);
2. `LACLAUGPT_RUNTIME_PROFILE`;
3. the opt-in file at `LACLAUGPT_RUNTIME_PROFILE_FILE` or `~/.config/laclaugpt/profile`;
4. the default, `laskin`.

```bash
# one-off
LACLAUGPT_RUNTIME_PROFILE=localhost python step_1.py

# persistent opt-in for plain commands
python -c "from laclaugpt_data_analysis.runtime_profile import persist_profile; persist_profile('localhost')"

# see what would run
python -c "from laclaugpt_data_analysis.runtime_profile import resolve_profile, describe; print(describe(resolve_profile()))"
```

A run is expected to print `describe(...)` before it starts work, so the models answering are never a
guess. `missing_requirements(profile)` lists unset variables for a profile that needs them.

## Why the variable is not `LACLAUGPT_PROFILE`

Laskin's production environment already sets `LACLAUGPT_PROFILE=linux-server-distributed` — that is
the deployment profile read by `config.py`, not the runtime profile. Reusing the name would have made
every production process raise `unknown runtime profile` on first import. The runtime selector is
therefore `LACLAUGPT_RUNTIME_PROFILE`, and `linux-server-distributed` is accepted as an alias for
`laskin`.

## Refusals

`RuntimeProfile.require("video")` raises `UnsupportedModalityError` on laskin and localhost. A video
job routed to the wrong machine must fail loudly rather than half-run: Roihu is the only environment
with the video-capable model, and a silent "pending forever" is worse than an error.

## What this does not do yet

- No step reads the profile yet; this increment is the resolution and model table, so Laskin's
  behaviour is unchanged.
- No plain `python step_N.py` entry points, no verbose localhost logging, no CLI verbs. Those are the
  next increments of #642.
- No Roihu changes: its profile is declared, not deployed.
