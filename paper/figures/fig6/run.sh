#!/usr/bin/env bash
# Figure 6 from the tables of the Figure 6 chain (rule P2; chain code in fig6/chain/).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/fig6; mkdir -p $O
FIG6_BAND=0.71,1.73 FIG6_PIC="DB5_hypotheticalMOF_1002240_0_0_3_13_9_12=$PWD/figures/fig6/linker_redraw/linker_prNDC_zigzag.png" \
  $PY figures/fig6/draw_release.py $T6/out_median_p2 $O --pick DB1-MIL47V-BDC_B_No4 DB5-hypotheticalMOF_1002240_0_0_3_13_9_12
