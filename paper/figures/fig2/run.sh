#!/usr/bin/env bash
# Figure 2 on the release tables joined by framework id; also the refcode-join trace that Figure 4a takes its record names from.
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/fig2; mkdir -p $O/coverage $O/variants $O/refcode_join
FAM=$(head -1 $BYFW/trace_family.txt)
$PY figures/fig2/coverage.py --csv-dir $BYFW --out $O --tables $O/coverage --figures $O/variants
$PY figures/fig2/coverage_grid.py --families $O/coverage/coverage_families.csv --out $O --figures $O/variants
$PY figures/fig2/fig2.py --csv-dir $BYFW --family $FAM --coverage $O/coverage_grid_numbers.md --out $O --join framework --family-codes $BYFW/family_codes.tsv --panel-b bars
$PY figures/fig2/fig2.py --csv-dir $REL --coverage $O/coverage_grid_numbers.md --out $O/refcode_join
