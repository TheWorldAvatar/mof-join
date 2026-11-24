"""Questions figure on the grouped set (after the list of questions is now long, the
paper selects, the rest goes to Zenodo; "we may have grounds to rethink the figure"). Single column.

  (a) Every question answered on the release, as one dot, in rows by what it asks (the nine groups of
      twa-mof/benchmarks/question-set_2026-11-13.md). Purple: the question needs two or more databases.
      Grey: one database, or none. Filled: listed in the SI, with an answer checked in SQL and SPARQL
      (the 21 benchmark questions and the questions on the extended ontology, column in_si).
      Ring: the wider set of questions.
      Reads questions_groups.csv next to this script; only rows with status "answered" are drawn, so the
      panel follows the table when more questions are answered.
  (b) Unchanged from fig_questions_simple.py: one question that needs three databases, answered.

Reads the frozen tables (results/inputs_2026-10-27, or the folder in the environment variable CSV_DIR).
REDO ON THE FINAL RELEASE.

Run (where Arial is installed):
    cd paper
    ~/.venvs/mof/bin/python figures/fig3/fig3.py
Writes fig3.pdf / .tiff / .png next to this script.
"""
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fig_questions_matrix as m  # noqa: E402  (loads the shared style)

style = m.style
CSV_DIR = Path(os.environ.get("CSV_DIR", HERE.parent.parent / "results" / "inputs_2026-10-27"))
T_MIN, U_MIN, DF_MIN, LABEL_MIN = 400.0, 2.0, 3.3, 3
DARK, MID, GREY, PURPLE = "#2D2D2D", "#7A7A7A", "#C9C9C9", "#440154"
ONE = "#A3A3A3"  # panel a: a question that needs one database, or none
FS = 7
import argparse  # noqa: E402
ap = argparse.ArgumentParser()
ap.add_argument("--panels", choices=["both", "search"], default="both",
                help="both (default) = (a) the questions and (b) the search; search = the search panel alone, single column, "
                     "no panel letter or title (the questions are in a table in the text)")
ap.add_argument("--out", type=Path, default=HERE, help="output folder (default: next to this script)")
A = ap.parse_args()
LABELS = {1: "Same MOF in several databases", 2: "Counting MOFs across databases",
          3: "Measured, simulated, predicted", 4: "Experimental and hypothetical",
          5: "Synthesis", 6: "One value from one database", 7: "How values are stored",
          8: "Checks on the data", 9: "No answer in the data"}

# ------------------------------------------------------------------ data for panel a
q = pd.read_csv(HERE / "questions_groups.csv")
q = q[q["status"] == "answered"]
n_all, n_multi, n_si = len(q), int(q["two_or_more"].sum()), int(q["in_si"].sum())
print(f"panel a: {n_all} questions answered; {n_multi} need two or more databases; {n_si} listed in the SI")
print(q.groupby("group").agg(questions=("id", "size"), two_or_more=("two_or_more", "sum"), in_si=("in_si", "sum")))

# ------------------------------------------------------------------ data for panel b
fam = lambda s: s.astype(str).str.extract(r"^(?:DB\d+-)?([A-Z]{6})", expand=False)
arc = pd.read_csv(CSV_DIR / "arc_mof_exp_final.csv", low_memory=False,
                  usecols=["Name", "Experimental", "Df", "post_combustion_vsa_mmol_g_uptake"])
arc = arc[(arc["Experimental"] == True) & (arc["Df"] >= DF_MIN)].dropna(subset=["post_combustion_vsa_mmol_g_uptake"])  # noqa: E712
arc["fam"] = fam(arc["Name"])
tsd = pd.read_csv(CSV_DIR / "full_TSD_data_edited.csv", usecols=["refcode", "assigned_T_decomp (°C)"])
tsd["fam"] = fam(tsd["refcode"])
ws = pd.read_csv(CSV_DIR / "labels_WS24s_edited.csv", usecols=["refcode", "Burtch label"])
ws["fam"] = fam(ws["refcode"])
d = pd.concat([arc.groupby("fam")["post_combustion_vsa_mmol_g_uptake"].median().rename("uptake"),
               tsd.groupby("fam")["assigned_T_decomp (°C)"].median().rename("t_decomp"),
               ws.groupby("fam")["Burtch label"].min().rename("label")], axis=1)
both = d.dropna(subset=["uptake", "t_decomp"])
sta = both[both["label"] >= LABEL_MIN]
rest = both[~(both["label"] >= LABEL_MIN)]
stable_all = d[d["label"] >= LABEL_MIN]
s2 = stable_all[stable_all["t_decomp"] >= T_MIN]
s3 = s2[s2["uptake"] >= U_MIN]
print(f"panel b: stable in water {len(stable_all):,} -> and >= {T_MIN:.0f} °C {len(s2):,} -> and >= {U_MIN:.0f} mmol/g {len(s3):,}")

# ------------------------------------------------------------------ search panel alone (--panels search)
if A.panels == "search":
    W, H = style.SINGLE_CM, 6.8
    fig = plt.figure(figsize=(W / 2.54, H / 2.54))
    b = fig.add_axes([1.15 / W, 1.05 / H, (W - 1.35) / W, (H - 1.25) / H])
    xmax, ymax = 660, float(both["uptake"].max()) * 1.05
    b.fill_between([T_MIN, xmax], U_MIN, ymax, color="#F3F3F3", zorder=0, lw=0)
    b.scatter(rest["t_decomp"], rest["uptake"], s=2, color=GREY, lw=0, rasterized=True, zorder=1)
    b.scatter(sta["t_decomp"], sta["uptake"], s=10, color=PURPLE, lw=0, zorder=3)
    b.axvline(T_MIN, color=MID, lw=0.6, ls=(0, (3, 2)), zorder=2)
    b.axhline(U_MIN, color=MID, lw=0.6, ls=(0, (3, 2)), zorder=2)
    b.set_xlim(100, xmax)
    b.set_ylim(0, ymax)
    b.text(xmax - 8, ymax * 0.97, f"{len(s3)} MOFs", fontsize=FS + 0.5, color=PURPLE, weight="bold", ha="right", va="top")
    b.set_xlabel("Decomposition temperature, measured (°C)\nMOFSimplify", fontsize=FS, linespacing=1.25)
    b.set_ylabel("CO$_2$ uptake, simulated (mmol g$^{-1}$)\nARC-MOF", fontsize=FS, linespacing=1.25)
    b.tick_params(labelsize=FS, length=2.5)
    for side in ("top", "right"):
        b.spines[side].set_visible(False)
    b.scatter([], [], s=10, color=PURPLE, lw=0, label="water-stable (WS24)")
    b.scatter([], [], s=6, color=GREY, lw=0, label="not stable or not measured")
    b.legend(loc="upper left", fontsize=FS, frameon=False, handletextpad=0.2, borderaxespad=0.1, labelspacing=0.3)
    A.out.mkdir(parents=True, exist_ok=True)
    style.save(fig, A.out, "fig3")
    box = lambda df: df[(df["t_decomp"] >= T_MIN) & (df["uptake"] >= U_MIN)]
    rest_nolabel = rest[rest["label"].isna()]
    (A.out / "fig3_numbers.md").write_text("\n".join([
        "# Figure 3 (search panel alone) numbers", "",
        f"- points: water-stable (purple) {len(sta)}, other (grey) {len(rest)} = no WS24 label {len(rest_nolabel)} + label below {LABEL_MIN} {len(rest) - len(rest_nolabel)}",
        f"- shaded region (>= {T_MIN:.0f} °C and >= {U_MIN:.0f} mmol/g): purple {len(box(sta))}, grey {len(box(rest))} "
        f"(no WS24 label {len(box(rest_nolabel))}, label below {LABEL_MIN} {len(box(rest)) - len(box(rest_nolabel))})",
        f"- chain: stable in water {len(stable_all)} -> and >= {T_MIN:.0f} °C {len(s2)} -> and >= {U_MIN:.0f} mmol/g {len(s3)}",
        f"- pores open (Df >= {DF_MIN} A) for every ARC-MOF uptake used; families joined by the six-letter refcode stem", ""]),
        encoding="utf-8")
    sys.exit(0)

# ------------------------------------------------------------------ figure
W, H = style.SINGLE_CM, 11.6
fig = plt.figure(figsize=(W / 2.54, H / 2.54))
cm = lambda x0, y0, w, h: fig.add_axes([x0 / W, y0 / H, w / W, h / H])

# (a) one dot per question, in rows by group
LEFT = 3.9
a = cm(LEFT, 7.95, W - LEFT - 0.15, 3.15)
groups = sorted(LABELS)
for row, g in enumerate(groups):
    sub = q[q["group"] == g].sort_values(["two_or_more", "in_si"], ascending=[False, False])
    for i, (_, r) in enumerate(sub.iterrows()):
        col = edge = PURPLE if r["two_or_more"] else ONE
        if r["in_si"]:
            a.scatter(i, row, s=17, color=col, lw=0, zorder=3)
        else:
            a.scatter(i, row, s=13, facecolor="white", edgecolor=edge, lw=0.7, zorder=3)
a.set_xlim(-0.6, q.groupby("group").size().max() - 0.4)
a.set_ylim(len(groups) - 0.5, -0.5)
a.set_yticks(range(len(groups)))
a.set_yticklabels([LABELS[g] for g in groups], fontsize=FS)
a.set_xticks([])
for side in ("top", "right", "left", "bottom"):
    a.spines[side].set_visible(False)
a.tick_params(length=0, pad=3)
h = [plt.Line2D([], [], marker="o", ls="", ms=4.2, color=PURPLE, label=f"two or more databases ({n_multi})"),
     plt.Line2D([], [], marker="o", ls="", ms=4.2, color=ONE, label="one database, or none"),
     plt.Line2D([], [], marker="o", ls="", ms=4.2, color=DARK, label=f"Supporting Information ({n_si})"),
     plt.Line2D([], [], marker="o", ls="", ms=3.6, mfc="white", mec=DARK, mew=0.7, label="deposit only")]
fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.45 / W, 6.98 / H), ncol=2, fontsize=FS, frameon=False,
           handletextpad=0.1, columnspacing=0.8, labelspacing=0.3, borderaxespad=0)
fig.text(0.1 / W, (H - 0.12) / H, "a", fontsize=8.5, weight="bold", color=DARK, va="top")
fig.text(0.5 / W, (H - 0.14) / H, f"The {n_all} questions answered, by what they ask", fontsize=FS + 0.5, weight="bold",
         color=DARK, va="top")

# (b) scatter
b = cm(1.15, 1.05, W - 1.35, 5.15)
xmax, ymax = 660, float(both["uptake"].max()) * 1.05
b.fill_between([T_MIN, xmax], U_MIN, ymax, color="#F3F3F3", zorder=0, lw=0)
b.scatter(rest["t_decomp"], rest["uptake"], s=2, color=GREY, lw=0, rasterized=True, zorder=1)
b.scatter(sta["t_decomp"], sta["uptake"], s=10, color=PURPLE, lw=0, zorder=3)
b.axvline(T_MIN, color=MID, lw=0.6, ls=(0, (3, 2)), zorder=2)
b.axhline(U_MIN, color=MID, lw=0.6, ls=(0, (3, 2)), zorder=2)
b.set_xlim(100, xmax)
b.set_ylim(0, ymax)
b.text(xmax - 8, ymax * 0.97, f"{len(s3)} MOFs", fontsize=FS + 0.5, color=PURPLE, weight="bold", ha="right", va="top")
b.set_xlabel("Decomposition temperature, measured (°C)\nMOFSimplify", fontsize=FS, linespacing=1.25)
b.set_ylabel("CO$_2$ uptake, simulated (mmol g$^{-1}$)\nARC-MOF", fontsize=FS, linespacing=1.25)
b.tick_params(labelsize=FS, length=2.5)
for side in ("top", "right"):
    b.spines[side].set_visible(False)
b.scatter([], [], s=10, color=PURPLE, lw=0, label="water-stable (WS24)")
b.scatter([], [], s=6, color=GREY, lw=0, label="not stable or not measured")
b.legend(loc="upper left", fontsize=FS, frameon=False, handletextpad=0.2, borderaxespad=0.1, labelspacing=0.3)
fig.text(0.1 / W, 6.75 / H, "b", fontsize=8.5, weight="bold", color=DARK, va="top")
fig.text(0.5 / W, 6.73 / H, "One question, three databases", fontsize=FS + 0.5, weight="bold", color=DARK, va="top")

style.save(fig, A.out, "fig3")
