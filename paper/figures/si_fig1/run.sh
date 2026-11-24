#!/usr/bin/env bash
# SI Figure 1 (a drawing; no input files).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/si_fig1; mkdir -p $O
$PY figures/si_fig1/si_fig1.py --out $O
