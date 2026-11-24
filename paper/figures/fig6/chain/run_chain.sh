#!/usr/bin/env bash
# The Figure 6 chain on the definitions of the joined database. Copies of the four chain scripts in scripts/;
# fig6.py is run in place (read only) with its outputs in fig/. Timings per step in run.log.
set -u
L=${L:-$(git rev-parse --show-toplevel)}
F=$L/results/final_figures_20261122/_inputs_check/fig6_release
X=$F/stack; C=$F/tables; O=$F/out; G=$F/fig
MOFID=$L/results/inputs_release_20261118/_extra/records_export.csv
PYD=$HOME/.venvs/mof-descriptors/bin/python; PY=$HOME/.venvs/mof/bin/python
CCDC=/mnt/d/CCDC/ccdc-software/csd-python-api/miniconda/python.exe
mkdir -p $F/scripts $O $G
cp $L/realised_hyp/realised_hyp.py $L/realised_hyp/recommend.py $L/realised_hyp/csd_not_made.py $L/realised_hyp/functionalisation.py $F/scripts/
cp $L/results/realised_hyp_release_mofid/csd_check.csv $L/results/realised_hyp_release_mofid/csd_hits_local.csv $O/   # earlier search cache
step(){ local n=$1; shift; local t0=$(date +%s); echo "== $n $(date +%T)"; "$@"; echo "== $n exit $? in $(( $(date +%s) - t0 )) s"; }
cd $L/../mof-descriptors
step realised_hyp $PYD $F/scripts/realised_hyp.py --stack $X --csv-dir $C --out $O --mofid $MOFID
step recommend1 $PYD $F/scripts/recommend.py --stack $X --csv-dir $C --out $O --mofid $MOFID --mofid-extra -
cd $L
step csd_not_made $CCDC "$(wslpath -w $F/scripts/csd_not_made.py)" --set c3 --out "$(wslpath -w $O)"
cd $L/../mof-descriptors
step recommend2 $PYD $F/scripts/recommend.py --stack $X --csv-dir $C --out $O --mofid $MOFID --mofid-extra -
step functionalisation $PYD $F/scripts/functionalisation.py --stack $X --out $O
cd $L
step fig6 $PY paper_figures/fig6/fig6.py --realised $O --core-csv $L/results/inputs_release_20261118/core2019final2.csv --out $G --si-out $G
echo "== all done $(date +%T)"
