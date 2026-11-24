#!/usr/bin/env bash
# Run in this folder, with the local stack's Postgres up:
#   bash run_pore_check.sh [path to CCDC python.exe]
# Step 1 picks candidate refcodes from Postgres; step 2 runs the CSD pore analyser on them.
set -euo pipefail
cd "$(dirname "$0")"
PY="${1:-$(find /mnt/d/CCDC -maxdepth 6 -name python.exe 2>/dev/null | grep -i python-api | head -1)}"
[ -x "$PY" ] || { echo "CCDC python.exe not found; pass its path as the first argument"; exit 1; }
mkdir -p out
echo "== stratum counts (aggregates)"
(cd .. && docker compose exec -T postgres psql -U postgres -d mofs -f -) < stratum_counts.sql
echo "== picking candidates -> out/candidates.csv"
(cd .. && docker compose exec -T postgres psql -U postgres -d mofs --csv -f -) < pick_candidates.sql > out/candidates.csv
echo "$(($(wc -l < out/candidates.csv) - 1)) candidates"
echo "== API check"
"$PY" "$(wslpath -w csd_check.py)"
echo "== pore analysis"
"$PY" "$(wslpath -w csd_pores.py)"
