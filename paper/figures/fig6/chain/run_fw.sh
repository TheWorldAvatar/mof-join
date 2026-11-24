#!/usr/bin/env bash
# per-framework C1 (recommend.py in scripts/), the CSD results of the 58 near candidates merged in, then draw
set -u
L=${L:-$(git rev-parse --show-toplevel)}
F=$L/results/final_figures_20261122/_inputs_check/fig6_release
X=$F/stack; C=$F/tables; O=$F/out
MOFID=$L/results/inputs_release_20261118/_extra/records_export.csv
PYD=$HOME/.venvs/mof-descriptors/bin/python; PY=$HOME/.venvs/mof/bin/python
step(){ local n=$1; shift; local t0=$(date +%s); echo "== $n $(date +%T)"; "$@"; echo "== $n exit $? in $(( $(date +%s) - t0 )) s"; }
cd $L/../mof-descriptors
step recommend_fw $PYD $F/scripts/recommend.py --stack $X --csv-dir $C --out $O --mofid $MOFID --mofid-extra -
step functionalisation $PYD $F/scripts/functionalisation.py --stack $X --out $O
cd $L
step draw $PY $F/draw_fig6_release.py
echo "== all done $(date +%T)"
