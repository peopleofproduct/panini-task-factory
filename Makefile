# Panini Task Factory — developer entry points.
# Targets are filled in as the pipeline lands (see docs/PLAN.md milestones).
#
# Prerequisites: Docker, Python 3.12, pnpm 10.12.1 (for repo tooling),
# harbor 0.25.x (`pip install "harbor==0.25.*"`), and API keys in .env.

PY ?= python3
VENV := .venv
BIN := $(VENV)/bin/factory

.PHONY: setup factory validate test lint clean

# One-command setup: venv + pinned deps + factory CLI on PATH via .venv.
setup:
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r requirements.txt

# Run the pipeline: ideate -> gates -> spec -> implement/testgen -> validate -> package.
factory:
	$(BIN) run --repo zod --n 5 --out tasks/

# Validate task packages with harbor lint/check + reward matrix.
# tasks/ = factory output; examples/golden/ = hand-built reference tasks.
TASK_DIRS := $(sort $(dir $(wildcard tasks/*/task.toml examples/golden/*/task.toml)))
validate:
	$(BIN) validate $(TASK_DIRS)

# Local checks for factory code itself.
test:
	$(BIN) --help >/dev/null && echo "factory CLI importable"

lint:
	$(VENV)/bin/ruff check factory/ || true

clean:
	rm -rf $(VENV) runs/
