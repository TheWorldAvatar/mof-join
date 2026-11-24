# Settings shared by every figure's run.sh (sourced; set any of them in the environment to override).
PY=${PY:-$HOME/.venvs/mof/bin/python}
REL=${RELEASE_INPUTS:-results/inputs_release_20261118}       # release tables: release_ext/export_tables.py, export_extras.py, release_inputs.py
BYFW=${BYFW:-${REL}_by_framework}                            # the same tables keyed by release framework id: release_ext/by_framework.py
T6=${FIG6_TABLES:-results/final_figures_20261122/_inputs_check/fig6_release}   # tables of the Figure 6 chain (fig6/chain/)
REDRAW=${REDRAW:-results/figures_redraw}                    # every run.sh writes into $REDRAW/<figure>/
