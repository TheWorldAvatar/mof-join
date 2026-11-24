#!/usr/bin/env bash
# SI numbers: pore-limiting diameter gap between databases, on the release tables joined by framework id (no figure).
set -eu
cd "$(dirname "$0")/../.."
. figures/env.sh
O=$REDRAW/si_numbers; mkdir -p $O/local_only
$PY figures/si_numbers/pld_gap.py --csv-dir $BYFW --out $O --tables $O/local_only --join framework
