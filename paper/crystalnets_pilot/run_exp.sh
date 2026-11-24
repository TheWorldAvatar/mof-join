#!/usr/bin/env bash
# CrystalNets (all-node clustering) on the public experimental structures, for Figure 5. One command, resumable.
# Run from the top folder, with the folder that holds qmof_database/relaxed_structures.zip and Core_mof_2019.zip:
#   bash crystalnets_pilot/run_exp.sh /path/to/downloads
# Steps: extract the QMOF and CoRE MOF 2019 CIFs (once), run CrystalNets on all cores (smallest structures first),
# write crystalnets_pilot/nets_exp.csv. Ctrl-C is safe at any point: what is done is still exported, and the same
# command carries on where it stopped. Then run figures/fig5/run.sh.
set -euo pipefail
RAW="${1:?give the folder with the QMOF and CoRE MOF 2019 downloads}"
W=crystalnets_pilot/work_exp
PY=${PY:-$HOME/.venvs/mof/bin/python}
mkdir -p "$W"
if [ ! -f "$W/manifest.csv" ]; then
  "$PY" crystalnets_pilot/exp_cifs.py --qmof "$RAW/qmof_database/relaxed_structures.zip" --core2019 "$RAW/Core_mof_2019.zip" --out "$W"
fi
trap 'echo "stopped; exporting what is done"' INT
julia -t auto crystalnets_pilot/run_crystalnets_resume.jl "$W" AllNodes || echo "CrystalNets stopped before the end; exporting what is done"
trap - INT
"$PY" crystalnets_pilot/export_exp_nets.py "$W" crystalnets_pilot/nets_exp.csv
