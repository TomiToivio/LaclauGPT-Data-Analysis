# Developing on this machine

This checkout is set up for hands-on work: a virtualenv with the dev extras, a `Makefile` whose targets
mirror CI, and a debugging configuration for VS Code. Everything below has been run here.

## One-time, per checkout

```bash
cd ~/repos/LaclauGPT-Data-Analysis
make venv          # python3 -m venv .venv && pip install -e '.[dev]'
make doctor        # python, package, tooling, MongoDB and Redis reachability
```

`make doctor` is the first thing to run when something behaves oddly: it answers "is this my code or my
environment" before you spend an hour on the wrong question.

## The loop while you edit

```bash
make test-fast     # analysis/phase_1 only, -x: the package you are most likely touching
make test-last     # only the tests that failed last time
make lint          # ruff rules + formatting check, exactly what CI runs
make fmt           # rewrite formatting and apply safe fixes
```

`make test` is the whole suite (about 2,200 checks, several minutes). `make ci` is `lint` + `test` — the same
two things GitHub runs, so a green `make ci` means a green pull request.

A single test, with a traceback and the debugger on failure:

```bash
.venv/bin/python -m pytest tests/test_issue_675_no_populism_gate.py -x -vv
.venv/bin/python -m pytest analysis/phase_1/tests/test_video_model_call.py::TestTheRequest -x --pdb
```

## Debugging

**Breakpoints in a test:** `.venv/bin/python -m pytest path::test_name --pdb` drops you into `pdb` at the
failure. `-s` shows print output instead of capture.

**VS Code** — `.vscode/launch.json` is present locally (that directory is gitignored, so it is per-machine,
not shared):

- *pytest: current file* — runs the file you have open under the debugger;
- *pytest: whole suite* — the same, everything, with `-x`;
- *python: current file* — a plain script run, for `analysis/phase_1/model_outputs.py` and friends.

Breakpoints, stepping and the call stack work normally in all three.

**Reading a phase-1 run:** `Phase1Store` keeps every step's status, output and error. When a step fails the
run stops and the failure is stored, so a re-run repeats exactly that step — which is why `.venv/bin/python
analysis/phase_1/demo.py --full` is a cheap way to see the whole pipeline's shape without a model.

## Running against a real model

Credentials live outside the repository, in one 0600 file you source:

```bash
# ~/.config/laclaugpt/api.env  (not in git, not in any checkout)
export DASHSCOPE_API_KEY="…"
export DASHSCOPE_BASE_URL="https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
export LACLAUGPT_VIDEO_MODEL="qwen3.8-flash"
export LACLAUGPT_MAX_TOKENS=8192
```

Then, in a shell:

```bash
set -a; . ~/.config/laclaugpt/api.env; set +a

make api          # one real video call, prints the reply and the token usage
```

`make api` runs `scripts/api_smoke.py`, which is the reference snippet as a script: base64 video, a `video_url`
data URL and the instruction in the same user message, `chat.completions` through the `openai` client. Measured
here: 672 tokens for a two-second clip, reply in ~10 s. `CLIP=/path/to/other.mp4 make api` sends something else.

Phase 1 reads the same variables — `DASHSCOPE_API_KEY`/`DASHSCOPE_BASE_URL` and the `LACLAUGPT_VIDEO_*`
equivalents are both accepted — so the harness runs against the identical endpoint:

```bash
.venv/bin/python analysis/phase_1/model_outputs.py --cases text image --out ./data/exports/phase_1_reports
```

`--out` must live below `LACLAUGPT_DATA_DIR` (default `./data`), so reports never land in the source tree. The
harness writes a dated report with the model, the endpoint host, the prompt-set digest and per-case checks.

The `openai` client is installed in this checkout's venv for convenience; it is **not** a dependency of the
package — `scripts/api_smoke.py` is the only thing that imports it, and it says so if it is missing.

## The local endpoint, in one line

`DASHSCOPE_BASE_URL` points at a hosted Qwen-compatible endpoint. For a truly local model, unset it and the
package falls back to `http://127.0.0.1:8000/v1` — the same request shape, no code change.

## Local services

Both run on this machine, loopback only:

| service | address | notes |
| --- | --- | --- |
| MongoDB 9.0.8, replica set `rs0` | `mongodb://localhost:27017/laclaugpt` | single-node set: transactions and change streams work |
| Redis 8.12.0 | `redis://localhost:6379/0` | requires the password from the private env file |

Credentials live in ignored env files, never here:

```bash
set -a; . ~/repos/LaclauGPT-Data-Collection/data/config/ai26-localhost.env; set +a
```

`LACLAUGPT_MONGODB_URI` values contain `&authSource=…`; when you write them into a shell-sourced file, quote
the value — unquoted, bash backgrounds half the assignment and the service silently keeps an old URI.

## Where the code is

```
src/laclaugpt_data_analysis/   the importable package (distributed worker, storage, tools)
laclaugpt/step_01..step_07     the frozen scientific pipeline — Tomi-locked (AGENTS.md), do not edit
analysis/phase_1/              the new social-semiotics package: five steps, a store, an injected model
analysis/phase_1/tools/        the prompt audit (digests, boundary checks)
tests/                         legacy suite, one file per issue
docs/                          researcher-facing documents; docs/README.md indexes them
```

## Branch policy

`main` is stable. Work on a feature branch cut from `development` and open the pull request against
`development`; promotion to `main` is a deliberate release decision. The legacy pipeline, its entry points and
running jobs stay untouched — the new packages are built beside them.

## Habits that keep CI green

- run `make fmt` before `make lint`; the lint gate also checks formatting;
- a new document under `docs/` must be added to `docs/README.md` (`tests/test_docs_index.py` enforces it);
- a new Python file must pass `ruff format --check` — the CI lint job formats **new** files strictly;
- fixtures are synthetic: no corpus text, no real handles beyond the public pilot targets, no credentials.
