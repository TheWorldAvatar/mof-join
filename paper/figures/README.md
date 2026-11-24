# Figures of the paper

One folder per figure of "Metal-Organic Framework Databases Side by Side: Agreement, Gaps and Links". Each folder holds
the code that drew the final version and a `run.sh` that redraws it from the release tables. `env.sh` sets the shared
paths, and `style.py` holds the shared figure style (Arial, text 7 pt or larger, RSC column widths).

Redraw everything and compare each figure with the final files (about 10 to 20 minutes, no database):

    cd paper
    bash figures/run_all.sh

Output goes to `results/figures_redraw/<figure>/`, and the comparison to `results/figures_redraw/compare_final.md`.
To redraw one figure, run `bash figures/fig4/run.sh`, for example.

| folder | figure | reads |
|---|---|---|
| `fig1/` | the databases and how they relate (a drawing) | nothing |
| `fig2/` | records per database, frameworks with two kinds of data | release tables joined by framework id (`coverage.py`, `coverage_grid.py`, then `fig2.py`) |
| `fig3/` | the search panel | release tables joined by framework id |
| `fig4/` | one framework traced across the databases; pore size agreement | the trace from `fig2/run.sh`, release tables joined by framework id (`agreement.py`, `trace_names.py`, then `fig4.py`) |
| `fig5/` | nets of experimental and hypothetical frameworks; the ARC-MOF map | release tables, the release MOFid runs (`_extra/fig2_identity.csv`), the ARC-MOF map in `results/full_kernel_map/` (`anchors/full_kernel_map.py`, then `uptake.py` and `pores.py` in this folder), the CrystalNets nets in `crystalnets_pilot/` |
| `fig6/` | realised hypotheticals, MIL-47(V) as the example | the tables of the Figure 6 chain (`fig6/chain/`, rule P2), linker pictures in this folder |
| `si_fig1/` | the ontology classes (a drawing) | nothing |
| `si_fig2/` | the Marie figure | no script: the file as delivered |
| `si_fig3/` | the added groups | `fig6/draw_release.py` on the chain tables without radical-linker variants |
| `si_fig4/` | pores closed to CO2 | release ARC-MOF table, candidates of the Figure 6 chain |
| `toc/` | graphical abstract | release CoRE MOF 2019 table |

The release tables are written by `release_ext/export_tables.py`, `export_extras.py` and `release_inputs.py` (into
`results/inputs_release_20261118/`), and `release_ext/by_framework.py` keys them by release framework id (into
`results/inputs_release_20261118_by_framework/`).

`fig6/chain/` is the code that turned the release tables into the Figure 6 tables (run order in `fig6/chain/README.md`).
It ran in `results/final_figures_20261122/_inputs_check/fig6_release/`, where its tables live, and its paths still point there.
The CSD search step needs the user's own CSD licence and the CSD Python API.
