#!/usr/bin/env bash
# Regenerate the ANTLR parser from grammar/EDL.g4.
#
#   scripts/gen_parser.sh            # writes dsl/antlr/ (committed)
#   scripts/gen_parser.sh OUT_DIR    # writes elsewhere (used by the tests)
#
# Needs Java and the ANTLR 4.13.2 tool jar in tools/ (or ANTLR_JAR=path).
# The jar is not committed; get it once with:
#   curl -fL -o tools/antlr-4.13.2-complete.jar \
#     https://repo1.maven.org/maven2/org/antlr/antlr4/4.13.2/antlr4-4.13.2-complete.jar
#   SHA-1: 7df86c341abb175a0f4b76a7845074cc45f82ff8
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
JAR="${ANTLR_JAR:-$ROOT/tools/antlr-4.13.2-complete.jar}"
OUT="${1:-dsl/antlr}"

if [ ! -f "$JAR" ]; then
  echo "error: ANTLR jar not found at $JAR (see the header of $0)" >&2
  exit 1
fi

cd "$ROOT"   # relative grammar path -> stable "Generated from" header
java -jar "$JAR" -Dlanguage=Python3 -visitor -Xexact-output-dir -o "$OUT" grammar/EDL.g4
rm -f "$OUT"/*.interp "$OUT"/*.tokens
touch "$OUT/__init__.py"
echo "generated $(ls "$OUT"/EDL*.py | wc -l) files in $OUT"
