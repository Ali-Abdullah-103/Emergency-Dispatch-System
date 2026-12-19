#!/usr/bin/env bash
# The single source of truth for "are the checks green?" (PROJECT_SPEC.md §0).
# Used before every commit, before every merge, by the pre-push hook and by CI.
#
#   bash scripts/check.sh                 # all default checks
#   bash scripts/check.sh --slow          # ... plus pytest -m slow
#   bash scripts/check.sh --python-only   # skip the frontend (CI python job)
#   bash scripts/check.sh --frontend-only # only the frontend (CI frontend job)
#
# Order: black -> mypy -> pytest (not slow, with coverage) -> [pytest -m slow]
#        -> frontend (only if frontend/package.json exists): npm ci, lint,
#           typecheck, test.
# Stops at the first failure and exits non-zero. Works in Git Bash on Windows.
set -euo pipefail

SLOW=0
PYTHON=1
FRONTEND=1
for arg in "$@"; do
  case "$arg" in
    --slow) SLOW=1 ;;
    --python-only) FRONTEND=0 ;;
    --frontend-only) PYTHON=0 ;;
    -h | --help)
      sed -n '2,13p' "$0"
      exit 0
      ;;
    *)
      echo "check.sh: unknown option '$arg' (try --help)" >&2
      exit 2
      ;;
  esac
done

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# Use the project virtualenv when there is one (Windows or POSIX layout),
# otherwise whatever `python` is on PATH (CI installs into it).
if [ -x .venv/Scripts/python.exe ]; then
  PY=.venv/Scripts/python.exe
elif [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
else
  PY=python
fi

step() { printf '\n==> %s\n' "$*"; }

if [ "$PYTHON" = 1 ]; then
  step "black --check ."
  "$PY" -m black --check .

  step "mypy (mypy.ini)"
  "$PY" -m mypy

  step "pytest -m 'not slow' with coverage"
  "$PY" -m pytest -m "not slow" --cov --cov-report=term-missing

  if [ "$SLOW" = 1 ]; then
    step "pytest -m slow"
    status=0
    "$PY" -m pytest -m slow || status=$?
    if [ "$status" = 5 ]; then
      echo "(no slow tests collected - OK)"
    elif [ "$status" != 0 ]; then
      exit "$status"
    fi
  fi
fi

if [ "$FRONTEND" = 1 ]; then
  if [ -f frontend/package.json ]; then
    step "frontend: npm ci, lint, typecheck, test"
    (
      cd frontend
      npm ci
      npm run lint
      npm run typecheck
      npm test
    )
  else
    step "frontend: skipped (no frontend/package.json)"
  fi
fi

printf '\nAll checks passed.\n'
