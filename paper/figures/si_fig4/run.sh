#!/usr/bin/env bash
# SI Figure 4 on the release ARC-MOF table and the candidates of the Figure 6 chain.
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/si_fig4; mkdir -p $O
$PY figures/si_fig4/si_fig4.py --arc $REL/arc_mof_exp_final.csv --candidates $T6/out_median_p2/candidates.csv --out $O
