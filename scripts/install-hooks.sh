#!/usr/bin/env bash
# Point git at the repository's hooks in .githooks/ (run once per clone).
set -euo pipefail
cd "$(dirname "$0")/.."
git config core.hooksPath .githooks
chmod +x .githooks/* scripts/*.sh 2>/dev/null || true
echo "hooks installed: core.hooksPath = $(git config --get core.hooksPath)"
