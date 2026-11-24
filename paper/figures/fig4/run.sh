#!/usr/bin/env bash
# Figure 4 on the release tables joined by framework id (runs fig2/run.sh first if its trace is missing).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/fig4; F2=$REDRAW/fig2; mkdir -p $O/variants $O/si
FAM=$(head -1 $BYFW/trace_family.txt)
[ -f $F2/trace_$FAM.csv ] && [ -f $F2/refcode_join/trace_HEBJAB.csv ] || bash figures/fig2/run.sh
$PY figures/fig4/agreement.py --csv-dir $BYFW --out $O --figures $O/variants --si $O/si
cp $F2/trace_$FAM.csv $O/trace_$FAM.csv
$PY figures/fig4/trace_names.py --family-trace $F2/refcode_join/trace_HEBJAB.csv --framework-trace $O/trace_$FAM.csv --family HEBJAB
$PY figures/fig4/fig4.py --trace $O/trace_$FAM.csv --agreement $O/agreement_numbers.md --out $O --join framework --panel-b within
