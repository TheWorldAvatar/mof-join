#!/usr/bin/env bash
# SI Figure 2: the Marie figure as delivered; there is no script, the file is copied.
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/si_fig2; mkdir -p $O
cp figures/si_fig2/si_fig2.pdf $O/
