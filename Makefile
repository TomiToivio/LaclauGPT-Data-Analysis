# Developer entry points for LaclauGPT-Data-Analysis.
#
# The rule this file follows: every target is something you would otherwise type by hand, and `make ci`
# is exactly what GitHub runs — so a green `make ci` here means a green pull request, not a near miss.

PY ?= .venv/bin/python
UV ?= uv
# CI gates **new** violations in changed files and the formatting of **added** files; the legacy tree is not
# ruff-clean and reformatting 244 files would bury a real diff. So the local targets mirror the gate rather
# than inventing a stricter rule the pull request will not honour.
BASE ?= origin/development
# Against the merge base **and** the working tree: an edit you have not committed yet is still the thing
# CI will judge once you push it.
# Tracked changes **and** files you have not added yet: `git diff` alone silently misses a brand-new file, which
# is how an unformatted `scripts/api_smoke.py` reached CI while `make lint` said it was fine.
CHANGED := $(shell { git diff --name-only --diff-filter=ACMR $(BASE) -- '*.py'; git ls-files --others --exclude-standard -- '*.py'; } 2>/dev/null | sort -u)
ADDED := $(shell git diff --name-only --diff-filter=A $(BASE) -- '*.py' 2>/dev/null)

.DEFAULT_GOAL := help
.PHONY: help venv install lint fmt test test-fast test-live test-last cov demo api doctor ci clean

help: ## list the targets
	@awk 'BEGIN {FS = ":.*##"} /^[a-z-]+:.*##/ {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

venv: ## create .venv with the pinned tooling (uv, because this checkout's venv has no pip)
	$(UV) venv --python 3.12 .venv
	$(UV) pip install --python $(PY) -e '.[dev]'

install: ## refresh the editable install after pulling
	$(UV) pip install --python $(PY) -e '.[dev]'

lint: ## exactly what CI gates: changed files for violations, added files for formatting
	@if [ -z "$(CHANGED)" ]; then echo "no Python changes against $(BASE); nothing to lint"; exit 0; fi
	@echo "added (formatting):   $(if $(ADDED),$(ADDED),none)"
	@if [ -n "$(ADDED)" ]; then $(PY) -m ruff format --check $(ADDED); fi
	@echo "changed (violations): $(CHANGED)"
	$(PY) -m ruff check $(CHANGED)

fmt: ## format and fix only the files you changed, so the diff stays reviewable
	@if [ -z "$(CHANGED)" ]; then echo "no Python changes against $(BASE); nothing to format"; exit 0; fi
	$(PY) -m ruff format $(CHANGED)
	$(PY) -m ruff check --fix $(CHANGED)

fmt-all: ## reformat the whole tree (noisy: the legacy code is not ruff-clean)
	$(PY) -m ruff format src tests analysis scripts laclaugpt tools

test-fast: ## the loop you run while editing: the new packages, fail fast
	$(PY) -m pytest analysis/phase_1 -x -q

test-live: ## the real thing: calls the model endpoint (needs LACLAUGPT_LIVE_API=1 and the api.env)
	@if [ -z "$$LACLAUGPT_LIVE_API" ]; then \
		echo "these tests call the real endpoint; run: LACLAUGPT_LIVE_API=1 make test-live" >&2; exit 2; fi
	@set -a; [ -f "$$HOME/.config/laclaugpt/api.env" ] && . "$$HOME/.config/laclaugpt/api.env"; set +a; \
		$(PY) -m pytest analysis/phase_1 -q -m live

test: ## the whole suite (slow: the legacy tests are ~2,200 checks)
	$(PY) -m pytest

test-last: ## only what failed last run, and stop at the first failure again
	$(PY) -m pytest --lf -x -q

cov: ## coverage over the package, skipping the fully covered files
	$(PY) -m pytest --cov=src/laclaugpt_data_analysis --cov-report=term-missing:skip-covered

api: ## one real video call to the configured endpoint (needs ~/.config/laclaugpt/api.env)
	@if [ ! -f "$$HOME/.config/laclaugpt/api.env" ]; then \
		echo "no ~/.config/laclaugpt/api.env; export DASHSCOPE_API_KEY and DASHSCOPE_BASE_URL instead" >&2; exit 2; fi
	@set -a; . "$$HOME/.config/laclaugpt/api.env"; set +a; \
		$(PY) scripts/api_smoke.py "$${CLIP:-data/exports/probe_clip.mp4}" "Describe this video chronologically."

demo: ## phase 1 over synthetic inputs with a stand-in model: no network, no credentials
	$(PY) analysis/phase_1/demo.py --full

doctor: ## what is set up and what is reachable, before blaming the code
	$(PY) scripts/doctor.py

ci: lint test ## exactly what the GitHub workflow runs

clean: ## remove caches and build artefacts, never data
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
