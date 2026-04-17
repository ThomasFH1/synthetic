UV ?= uv

.PHONY: help install format lint test check organize manifest validate preprocess-ct

help:
	@printf "Targets:\n"
	@printf "  install   Sync project dependencies with uv\n"
	@printf "  format    Run black and auto-fixable ruff rules\n"
	@printf "  lint      Run ruff and black in check mode\n"
	@printf "  test      Run pytest\n"
	@printf "  check     Run lint and tests\n"
	@printf "  organize  Normalize dropped source datasets into the working raw layout\n"
	@printf "  manifest  Build manifests from the expected raw data layout\n"
	@printf "  validate  Validate manifests and source files\n"
	@printf "  preprocess-ct  Preprocess active CT cohorts into data/interim\n"

install:
	$(UV) sync

format:
	$(UV) run black src scripts tests
	$(UV) run ruff check --fix src scripts tests

lint:
	$(UV) run ruff check src scripts tests
	$(UV) run black --check src scripts tests

test:
	$(UV) run pytest

check: lint test

organize:
	$(UV) run python scripts/organize_local_data.py

manifest:
	$(UV) run python scripts/make_manifest.py

validate:
	$(UV) run python scripts/validate_data.py

preprocess-ct:
	$(UV) run python scripts/preprocess_ct.py
