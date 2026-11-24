#!/usr/bin/env bash
# Figure 5 on the release tables, with the release MOFid runs (_extra/fig2_identity.csv from release_ext/release_inputs.py).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/fig5; mkdir -p $O/variants
$PY figures/fig5/shares.py --csv-dir $REL --identity $REL/_extra/fig2_identity.csv --out $O --figures $O/variants
$PY figures/fig5/fig5.py --shares $O/shares_numbers.md --out $O
