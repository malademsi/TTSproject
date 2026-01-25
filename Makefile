PY := .venv/bin/python
PIP := .venv/bin/pip
VENV := .venv

.DEFAULT_GOAL := help

.PHONY: help install install-dev test lint format typecheck run doctor clean

help: ## Affiche cette aide
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

$(VENV):
	python3 -m venv $(VENV)

install: $(VENV) ## Installe le paquet et les dependances de base
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"

install-all: $(VENV) ## Installe toutes les dependances (TTS Piper + interface Gradio)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev,tts,ui]"

test: ## Lance les tests
	$(PY) -m pytest -q

lint: ## Verifie le style (ruff)
	$(PY) -m ruff check src tests

format: ## Corrige le style automatiquement (ruff)
	$(PY) -m ruff check --fix src tests
	$(PY) -m ruff format src tests

typecheck: ## Verifie le typage (mypy)
	$(PY) -m mypy

run: ## Lance l'interface Gradio
	$(PY) -m audiobook ui

doctor: ## Diagnostic des dependances systeme
	$(PY) -m audiobook doctor

clean: ## Supprime les fichiers temporaires
	rm -rf build dist .pytest_cache .mypy_cache .ruff_cache
	find . -name "__pycache__" -type d -exec rm -rf {} +
