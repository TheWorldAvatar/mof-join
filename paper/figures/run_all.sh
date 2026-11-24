#!/usr/bin/env bash
# Redraw every final figure from the release tables into results/figures_redraw/ and compare each with the final folder
#. Nothing in results/final_figures_20261122/ or in the tables is written. About 10 to 20 minutes, no database.
#   cd paper
#   bash figures/run_all.sh
set -u
cd "$(dirname "$0")/.."
. figures/env.sh
mkdir -p "$REDRAW"; LOG=$REDRAW/run.log; : > "$LOG"
fails=0
for f in fig1 fig2 fig3 fig4 fig5 fig6 si_fig1 si_fig2 si_fig3 si_fig4 toc si_numbers; do
  t0=$(date +%s); echo "### $f" >> "$LOG"
  if bash figures/$f/run.sh >> "$LOG" 2>&1; then echo "  ok      $f ($(( $(date +%s) - t0 )) s)"
  else echo "  FAILED  $f (see $LOG)"; fails=$((fails + 1)); fi
done
echo "== $fails figure(s) failed; comparison with the final folder:"
"$PY" figures/compare_final.py
