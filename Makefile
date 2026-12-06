PYTHON ?= python3
VENV   ?= .venv
BIN    := $(VENV)/bin

.PHONY: install test lint format typecheck check clean

$(BIN)/python:
	$(PYTHON) -m venv $(VENV)

install: $(BIN)/python  ## Create the venv and install the package + dev tools
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -e ".[dev]"

test:  ## Run the test suite (never touches the real APIs)
	$(BIN)/pytest

lint:  ## Lint with ruff
	$(BIN)/ruff check src tests
	$(BIN)/ruff format --check src tests

format:  ## Auto-format and fix lint issues
	$(BIN)/ruff format src tests
	$(BIN)/ruff check --fix src tests

typecheck:  ## Static type check (mypy --strict)
	$(BIN)/mypy

check: lint typecheck test  ## Everything CI would run

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache build dist *.egg-info
