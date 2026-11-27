# paper/

The code behind the figures, the numbers in the text and the checks of the paper "Metal-Organic Framework Databases
Side by Side: Agreement, Gaps and Links". Everything here reads the joined database built in
[section 1 of the top README](../README.md), or tables exported from it. Run every command from this folder.

Outputs go to `results/`, which Git ignores. Many of them hold one row per source entry, including CSD entries, so they
stay on the machine that holds the CSD licence. The `*_report.md` and `*_numbers.md` files hold counts only.

## Order of the runs

1. Tables from the database (PostgreSQL settings from `PGHOST`, `PGPORT`, `PGDATABASE`; read only):

   ```bash
   python3 release_ext/export_tables.py      # the source tables the figures read -> results/inputs_release_20261118/
   python3 release_ext/export_extras.py      # framework of each entry, MOFid runs, NIST links -> .../_extra/
   ```

2. Tables without the database:

   ```bash
   python3 release_ext/release_inputs.py     # MOFid strings from the MOFid runs of the database
   python3 release_ext/by_framework.py       # the same tables keyed by framework id -> results/inputs_release_20261118_by_framework/
   ```

3. Figures. `figures/env.sh` sets the shared paths and the Python to use (`PY`, default `python3`;
   for example `export PY=~/venvs/mof/bin/python`). The figure code uses numpy, pandas, scipy, scikit-learn, matplotlib, cmweather,
   RDKit, Pillow and pypdf; the comparison with the final files also uses `pdftoppm` from poppler.

   ```bash
   bash figures/run_all.sh                   # every figure -> results/figures_redraw/<figure>/
   bash figures/fig4/run.sh                  # or one figure
   ```

   The folders, what each figure reads, and how the Figure 6 tables were made are in
   [figures/README.md](figures/README.md).

   `figures/example.ipynb` does steps 1 to 3 for Figures 2 and 4 and puts the counts of your run next to the
   paper's.

4. Checks:

   ```bash
   MOFS_CURATED=../knowledge_graph python3 checks/release_questions.py --out results/release_questions
   ```

   runs the 21 benchmark questions on the SQL route and writes `summary.md`, in which rows from CSD sources are counted,
   not shown. `release_ext/open_copy/` builds and checks a copy of the database without CSD rows and without the
   CoRE MOF 2025 rows modified from the CSD (see its README).

## Folders

| folder | what it holds |
| --- | --- |
| `figures/` | one folder per figure of the paper and its supplementary information, with `run.sh`, `run_all.sh` and `compare_final.py` |
| `release_ext/` | export of the tables from the database, keys by framework id, two counts quoted in the text, the open copy |
| `checks/` | the 21 benchmark questions on the database |
| `anchors/` | the map of the ARC-MOF descriptors shown in Figure 5 (`full_kernel_map.py`) |
| `realised_hyp/` | section 2.5: hypothetical frameworks that match a made framework |
| `structures/` | export and drawing of structures |
| `nist/` | carbon dioxide isotherms from the NIST adsorption database and the comparison with simulated uptakes |
| `csd/` | pore checks on CSD entries; needs the user's CSD licence and the CSD Python API |
| `crystalnets_pilot/` | CrystalNets nets of the public structures, read by Figure 5 (needs Julia and CrystalNets.jl) |

## Known limits

What runs without the CSD: with the open copy of the database (`release_ext/open_copy/`), Figures 1 to 3 and SI
Figures 1, 2 and 4 redraw; the figures below need more.

- **Figure 4** draws the pairs with a source that has no pore values (the CSD and CoRE MOF 2025 in the open copy) as
  grey cells, so it differs from the paper there.
- **Figure 5** needs the ARC-MOF map (`anchors/full_kernel_map.py`, then `figures/fig5/uptake.py` and `pores.py`) and
  the CrystalNets nets of the hypothetical structures (`crystalnets_pilot/nets_arcmof.csv` and `nets_boydwoo.csv`,
  from `crystalnets_pilot/README.md`; needs Julia). `shares.py` stops and names the file when one is missing. Our
  CrystalNets run on the experimental structures (`nets_exp.csv`) is optional; without it the panel uses the nets
  the databases give and differs from the paper.
- **Figure 6 and SI Figure 3** redraw from the Figure 6 tables, which the code in `figures/fig6/chain/` made, kept as
  it ran (see `figures/fig6/chain/README.md`). One of its steps searches the CSD.
- **The graphical abstract** needs a picture of MIL-47(V) drawn with `structures/render_mof.py`. The paper's picture
  is drawn from the CSD file; the CoRE MOF 2019 file of the same structure is open and works too (`toc.py --picture`).
- Two columns of the ARC-MOF table (node and linker SMILES, the provider's MOFid output) are copied from an earlier
  export of the provider's table (`export_tables.py --oct27`). Without that file they stay empty, and the script says so.
- `anchors/full_kernel_map.py` and `realised_hyp/` read the ARC-MOF descriptors (RACs and Zeo++ geometry from the ARC-MOF
  download) from a folder `data/full`; `realised_hyp/` runs from the folder that holds it (`cd ../mof-descriptors` in
  the usage lines).
- `si_fig2/` holds the Marie figure as delivered, with no script.
- Steps on CSD entries (`csd/`, `structures/export_cif.py`, `realised_hyp/csd_not_made.py`) need the CSD Python API:
  set `CCDC_PYTHON` to its interpreter.
