#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FAST=0
FULL_KATEX=0
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    --full) FULL_KATEX=1 ;;
    -h|--help)
      echo "Usage: ./scripts/check.sh [--fast] [--full]"
      echo "  --fast  Skip qseries-modern numeric verification and KaTeX pass"
      echo "  --full  Run full-corpus KaTeX render check across every dist/*.spool"
      exit 0
      ;;
    *)
      echo "Unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1 || { [ "$FAST" -eq 0 ] && ! python3 -c "import mpmath, sympy" >/dev/null 2>&1; }; then
  if [ -d "$ROOT/.direnv" ] && command -v direnv >/dev/null 2>&1; then
    exec direnv exec "$ROOT" "$0" "$@"
  elif [ -d "$ROOT/../autocrank-evals/.direnv" ] && command -v direnv >/dev/null 2>&1; then
    exec direnv exec "$ROOT/../autocrank-evals" "$0" "$@"
  elif [ -d "$ROOT/../autocrank/.direnv" ] && command -v direnv >/dev/null 2>&1; then
    exec direnv exec "$ROOT/../autocrank" "$0" "$@"
  fi
fi

PY=python3

echo "==> 1. Running converter unit and regression tests"
if [ "$FAST" -eq 1 ]; then
  "$PY" scripts/build.py test all --fast
else
  "$PY" scripts/build.py test all
fi

echo "==> 2. Checking registry.toml consistency"
"$PY" -c 'import tomllib, pathlib; d = tomllib.loads(pathlib.Path("registry.toml").read_text()); spools = d["spools"]; assert d["schema_version"] == 1 and len(spools) >= 1; print(f"registry.toml valid ({len(spools)} spools)")'

if ls dist/*.spool >/dev/null 2>&1; then
  echo "==> 3. Verifying dist/*.spool hashes against registry.toml"
  "$PY" scripts/build.py verify-registry

  echo "==> 4. Running shared audit gate across dist/*.spool"
  if [ "$FULL_KATEX" -eq 1 ]; then
    "$PY" scripts/build.py audit all --strict
  else
    "$PY" scripts/build.py audit all --skip-katex --strict
  fi
else
  echo "==> 3-4. Skipped dist/*.spool checks (no local dist/*.spool files present)"
fi

echo "All checks passed."
