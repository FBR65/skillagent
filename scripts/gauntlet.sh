#!/usr/bin/env bash
# GAUNTLET for skillagent, one command, every layer (SPEC §13).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== Testlauf"
uv run pytest

echo "== Abdeckung"
uv run pytest --cov=skillagent --cov-report=term-missing -q

echo "== Typen"
uv run mypy --strict src

echo "== Lint"
uv run ruff check .

echo "== Format"
uv run ruff format --check .

echo "== Mutation (handgeschrieben)"
bash scripts/mutants.sh

echo "== Testgesundheit (Reihenfolgezufall)"
uv run pytest -q -p randomly

echo "== fertig"
