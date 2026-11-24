#!/usr/bin/env bash
# remaining steps after the CSD search was stopped: recommend pass 2, functionalisation, fig6 (first version)
set -u
L=${L:-$(git rev-parse --show-toplevel)}
F=$L/results/final_figures_20261122/_inputs_check/fig6_release
X=$F/stack; C=$F/tables; O=$F/out; G=$F/fig
MOFID=$L/results/inputs_release_20261118/_extra/records_export.csv
PYD=$HOME/.venvs/mof-descriptors/bin/python; PY=$HOME/.venvs/mof/bin/python
step(){ local n=$1; shift; local t0=$(date +%s); echo "== $n $(date +%T)"; "$@"; echo "== $n exit $? in $(( $(date +%s) - t0 )) s"; }
cd $L/../mof-descriptors
step recommend2 $PYD $F/scripts/recommend.py --stack $X --csv-dir $C --out $O --mofid $MOFID --mofid-extra -
step functionalisation $PYD $F/scripts/functionalisation.py --stack $X --out $O
cd $L
step fig6 $PY paper_figures/fig6/fig6.py --realised $O --core-csv $L/results/inputs_release_20261118/core2019final2.csv --out $G --si-out $G
echo "== all done $(date +%T)"
