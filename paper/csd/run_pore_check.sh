#!/usr/bin/env bash
# Run in this folder, with the local stack's Postgres up:
#   bash run_pore_check.sh [the CSD Python API interpreter; default $CCDC_PYTHON]
# Step 1 picks candidate refcodes from Postgres; step 2 runs the CSD pore analyser on them.
set -euo pipefail
cd "$(dirname "$0")"
PY="${1:-${CCDC_PYTHON:-}}"
[ -x "$PY" ] || { echo "CSD Python API interpreter not found: pass its path as the first argument or set CCDC_PYTHON"; exit 1; }
winpath(){ if command -v wslpath >/dev/null; then wslpath -w "$1"; else echo "$1"; fi; }   # Windows path only under WSL
mkdir -p out
echo "== stratum counts (aggregates)"
(cd .. && docker compose exec -T postgres psql -U postgres -d mofs -f -) < stratum_counts.sql
echo "== picking candidates -> out/candidates.csv"
(cd .. && docker compose exec -T postgres psql -U postgres -d mofs --csv -f -) < pick_candidates.sql > out/candidates.csv
echo "$(($(wc -l < out/candidates.csv) - 1)) candidates"
echo "== API check"
"$PY" "$(winpath csd_check.py)"
echo "== pore analysis"
"$PY" "$(winpath csd_pores.py)"
