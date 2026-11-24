# CrystalNets nets for Figure 5

Figure 5 compares the nets of experimental and hypothetical frameworks with one net assignment for both sides:
CrystalNets.jl with all-node clustering. `figures/fig5/shares.py` reads the nets from this folder when the files exist:
`nets_exp.csv` (experimental structures), `nets_arcmof.csv` and `nets_boydwoo.csv` (hypothetical structures). The
files are not in the repository; the scripts here make them from the public structures. CSD CIFs are not used.

Requirements: Julia with CrystalNets.jl, and Python with pandas.

**Experimental structures** (QMOF relaxed structures and CoRE MOF 2019 CIFs), one command from the top folder:

    bash crystalnets_pilot/run_exp.sh /path/to/downloads   # holds qmof_database/relaxed_structures.zip and Core_mof_2019.zip

1. `exp_cifs.py` copies the CIFs out of the two zips (nested zips and tars included) into `work_exp/cifs/` and writes
   `work_exp/manifest.csv`. The zips are only read; the CIFs take about 1 GB.
2. `run_crystalnets_resume.jl` runs CrystalNets on all cores, smallest structures first, and appends each result to
   `work_exp/crystalnets_v2.tsv` as it goes. Most structures take a hundredth of a second; a few very large cells take
   much longer. Ctrl-C is safe at any point, and the same command carries on where it stopped. A structure that was
   cut off twice is recorded as an error and skipped. CrystalNets' own warnings about a structure (disordered input,
   suspicious connectivity) go in a warning column.
3. `export_exp_nets.py` writes `nets_exp.csv` (source, entry, CrystalNets net, warning) and prints, per source, the share
   with an RCSR-named net, an unnamed net or no net, the share with a warning, and the CPU time.

Check: on the 4,001 structures that CoRE MOF 2025 also gives a net for, these nets matched the published ones for 99.5%;
the clean and freeONLY files of the same refcode gave the same net 99.8% of the time; about 1% of structures drew a
CrystalNets warning.

**Hypothetical structures** (ARC-MOF, Boyd-Woo): `sample_cifs.py` extracts the CIFs (all of them, or a sample with
`--n`) with a manifest, `run_crystalnets.jl` or `run_crystalnets_resume.jl` runs CrystalNets on them, and
`export_nets.py` writes the per-entry table, for example:

    python crystalnets_pilot/export_nets.py crystalnets_pilot/work crystalnets_pilot/nets_boydwoo.csv "Boyd-Woo"

Then run `bash figures/fig5/run.sh`.
