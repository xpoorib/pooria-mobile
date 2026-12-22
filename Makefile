PYTHON ?= python3
VENV ?= .venv
PIP = $(VENV)/bin/pip
PY = $(VENV)/bin/python

.PHONY: help venv test host-e2e embed-test doctor sim-calc fetch clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

venv: ## Create a local virtualenv with the CLI installed (editable)
	$(PYTHON) -m venv $(VENV)
	$(PIP) install -e .

test: venv ## Run the unit/integration test suite (host-e2e parts skip without `por`)
	$(PY) -m unittest discover -s tests -v

fetch: ## Fetch pinned pooria-language sources into third_party/
	$(PYTHON) scripts/fetch-pooria.py
	$(MAKE) -C third_party/pooria-language -s

host-e2e: fetch venv ## Full host tests with a real `por` binary + embed runner
	POR_BIN=$(CURDIR)/third_party/pooria-language/por POORIA_SRC=$(CURDIR)/third_party/pooria-language $(PY) -m unittest discover -s tests -v

embed-test: host-e2e ## Alias for host-e2e (includes the native embed-runner test)

doctor: ## Run toolchain diagnostics
	$(PY) -m pooria_mobile doctor || true

sim-calc: venv ## Try the calculator in the desktop simulator (scripted)
	$(PY) -m pooria_mobile new /tmp/pooria-calc-demo --template calculator --force
	printf 'tap d7\ntap add\ntap d8\ntap equals\n' > /tmp/pooria-calc.script
	POR_BIN=$(CURDIR)/third_party/pooria-language/por $(PY) -m pooria_mobile run --project /tmp/pooria-calc-demo --script /tmp/pooria-calc.script --no-fetch

clean: ## Remove build artifacts (not sources, not signing files)
	rm -rf build dist .pooria-mobile/__pycache__ tests/__pycache__
	find . -name __pycache__ -type d -not -path './third_party/*' -not -path './.venv/*' | xargs -r rm -rf
