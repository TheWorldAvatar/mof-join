#!/usr/bin/env bash
# Figure 1 (a drawing; no input files).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/fig1; mkdir -p $O
$PY figures/fig1/fig1.py --out $O
