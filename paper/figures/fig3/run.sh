#!/usr/bin/env bash
# Figure 3 (search panel) on the release tables joined by framework id.
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/fig3; mkdir -p $O
env CSV_DIR=$BYFW $PY figures/fig3/fig3.py --panels search --out $O
