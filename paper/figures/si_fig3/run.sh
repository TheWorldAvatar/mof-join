#!/usr/bin/env bash
# SI Figure 3: Figure 6 code on the chain tables without the radical-linker variants (fig6/chain/fig_median/si3_clean/radicals.py).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/si_fig3; mkdir -p $O
FIG6_BAND=0.71,1.73 FIG6_PIC="DB5_hypotheticalMOF_1002240_0_0_3_13_9_12=$PWD/figures/fig6/linker_redraw/linker_prNDC_zigzag.png" \
  $PY figures/fig6/draw_release.py $T6/fig_median/si3_clean/out_si3_clean $O --pick DB1-MIL47V-BDC_B_No4 DB5-hypotheticalMOF_1002240_0_0_3_13_9_12
