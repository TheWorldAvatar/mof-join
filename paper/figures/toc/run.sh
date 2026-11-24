#!/usr/bin/env bash
# Graphical abstract on the release CoRE MOF 2019 table.
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/toc; mkdir -p $O
$PY figures/toc/toc.py --core-csv $REL/core2019final2.csv --out $O
