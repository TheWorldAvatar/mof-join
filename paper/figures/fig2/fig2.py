"""Figure 2: the sources in the knowledge graph, and what joining them adds.

Run from the top folder on the exported tables:
    ~/.venvs/mof/bin/python figures/fig2/fig2.py --csv-dir results/inputs_2026-10-27                  # traces HEBJAB
    ~/.venvs/mof/bin/python figures/fig2/fig2.py --csv-dir results/inputs_2026-10-27 --family IMIDZB

Panel (a): records per source, coloured by whether the source holds measured or computed data, grouped
into experimental and hypothetical frameworks, with the key each source is linked by.
Panel (b): refcode families that hold two kinds of data (drawn by fig4.py's coverage panel from
figures/fig2/coverage_grid_numbers.md; run coverage_grid.py first if that file is missing).
Also writes trace_<FAMILY>.csv: every value the sources hold for one CSD refcode family, with the source record
and how the value was obtained. fig4.py draws it as Figure 4a, so run this script before fig4.py.

CSD licence: CSD values are never shown; the trace gives only the number of CSD entries in the family.
"""
import argparse, re
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, 7-8 pt text, RSC column widths (figures/style.py)
from matplotlib.patches import Patch, Rectangle
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
import matplotlib.ticker

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
REFCODE = re.compile(r"^[A-Z]{6}([0-9]{2})?$")
C_MEAS, C_COMP, C_DARK, C_MID, C_GRID = "#E69F00", "#56B4E9", "#2D2D2D", "#7A7A7A", "#E5E5E5"
# Famous frameworks: refcode family and the names they go by in name-keyed sources (NIST, Park)
FAMOUS = {"HKUST-1": ("FIQCEN", ["HKUST-1", "CuBTC", "Cu-BTC", "Cu3(BTC)2"]),
          "MOF-5": ("SAHYIK", ["MOF-5", "IRMOF-1"]),
          "UiO-66": ("RUBTAK", ["UiO-66"])}
# --join framework (figures/fig2/run.sh): the tables hold a six-letter code of the release's framework id in
# place of each refcode, so a "family" is a framework; FAMILY_CODES maps a refcode family to the code of the framework
# that holds most of its CSD entries (release_ext/by_framework.py writes family_codes.tsv)
JOIN, FAMILY_CODES = "family", {}


def join_word(family_text, framework_text):
    return framework_text if JOIN == "framework" else family_text


def link_word(key):
    return join_word(key, "framework") if key == "refcode" else key


def family(s):
    s = s.astype(str).str.strip().str.upper()
    return s.where(s.str.match(REFCODE)).str[:6]


def name_match(field, name):
    """Exact name inside a free-text field: 'UiO-66' matches 'UiO-66(Zr)', not 'UiO-66-NH2'."""
    return field.astype(str).str.contains(r"(?:^|[^A-Za-z0-9-])" + re.escape(name) + r"(?:[^A-Za-z0-9-]|$)",
                                          case=False, regex=True)


def read(csv_dir, f, cols):
    return pd.read_csv(csv_dir / f, usecols=cols, low_memory=False)


def load(csv_dir):
    """All tables needed, reduced to the columns used."""
    T = {}
    T["csd"] = read(csv_dir, "csd_final2.csv", ["CSD refcode"]).rename(columns={"CSD refcode": "refcode"})
    T["c19"] = read(csv_dir, "core2019final2.csv", ["filename_x", "csd_refcode", "PLD", "LCD", "ASR_FSR"])
    # Refcodes are read as in the gold questions (gold/views.sql): CoRE 2019 falls back on the file name when the
    # refcode field is empty (9,459 of 19,546 rows); QMOF reads the structure name first; ARC-MOF names built from a
    # paper identifier (DB12-ncomms7350-s2_clean) carry no refcode.
    rc = T["c19"].csd_refcode.astype(str).str.strip().str.upper()
    T["c19"]["refcode"] = rc.where(rc.str.match(REFCODE)).fillna(
        T["c19"].filename_x.astype(str).str.extract(r"^([A-Z]{6}[0-9]{0,2})_")[0])
    T["c25"] = read(csv_dir, "CR_CoRE_MOF_2025_merged_output2.csv",
                    ["coreid", "csd_refcode", "PLD (Å)", "LCD (Å)", "Thermal_stability", "Water_stability"])
    T["qmof"] = read(csv_dir, "qmoffinal.csv", ["qmof_id", "name", "csdrefcode", "info.synthesized", "info.pld",
                                                "info.lcd", "outputs.pbe.bandgap"])
    qn = T["qmof"].name.astype(str).str.extract(r"^(?:core_)?([A-Z]{6}[0-9]{0,2})(?:_|$)")[0]
    T["qmof"]["refcode"] = qn.where(qn.str.match(REFCODE, na=False)).fillna(T["qmof"].csdrefcode)
    T["arc"] = read(csv_dir, "arc_mof_exp_final.csv", ["Name", "Experimental", "Df", "Di", "post_combustion_vsa_mmol_g_uptake"])
    T["arc"]["exp"] = T["arc"].Experimental.astype(str).str.upper().isin(["TRUE", "T", "1"])
    T["arc"]["refcode"] = T["arc"].Name.astype(str).str.extract(r"^DB1[24]-([A-Za-z]{6}(?:[0-9]{2})?)(?:_|$)")[0]
    T["tsd"] = read(csv_dir, "full_TSD_data_edited.csv", ["refcode", "doi", "assigned_T_decomp (°C)",
                                                          "ANN_predicted_T_decomp (°C)", "Df (Å)", "Di (Å)"])
    w = pd.read_csv(csv_dir / "labels_WS24s_edited.csv")
    T["ws24"] = w.rename(columns={next(c for c in w.columns if c.startswith("Burtch label")): "label"})
    T["syn"] = pd.read_csv(csv_dir / "SynMOF_A_cleaned_output.csv")
    T["bio"] = read(csv_dir, "bio_final.csv", ["Refcode", "pore_limiting_diameter", "Biocompatibility"])
    T["nist"] = read(csv_dir, "nist_exp.csv", lambda c: c in ("doi", "material", "gas", "temperature_K", "linked"))
    T["park"] = read(csv_dir, "park_mof_final3.csv", ["name", "doi"])
    T["tob"] = read(csv_dir, "tobacco_final3.csv", ["name"])
    T["bw"] = read(csv_dir, "tobassco_final.csv", ["MOFname"])
    return T


def isotherms(nist):
    """NIST rows as isotherms: older tables have one row per pressure point, the exported tables one per isotherm."""
    return nist if "linked" in nist else nist.drop_duplicates(["doi", "material", "gas", "temperature_K"])


def inventory(T):
    """One row per source (QMOF and ARC-MOF split into experimental and hypothetical parts)."""
    q, a = T["qmof"], T["arc"]
    qexp = q["info.synthesized"].astype(str).str.upper().eq("TRUE")
    nist_iso = isotherms(T["nist"])
    if "linked" in nist_iso:  # the release holds the whole NIST database: count the isotherms it links to a framework
        nist_iso = nist_iso[nist_iso.linked.astype(str).str.lower().isin(["t", "true"])]
    rows = [  # label, records, unit, group, measured?, linked by, refcode column (for families), what it holds
        ("CSD", len(T["csd"]), "structures", "exp", True, "refcode", T["csd"].refcode, "crystal structures (diffraction)"),
        ("CoRE MOF 2019", len(T["c19"]), "structures", "exp", False, "refcode", T["c19"].refcode, "cleaned structures, pore geometry"),
        ("CoRE MOF 2025", len(T["c25"]), "structures", "exp", False, "refcode", T["c25"].csd_refcode, "pore geometry, ML-predicted stability"),
        ("QMOF, experimental", int(qexp.sum()), "structures", "exp", False, "refcode", q.refcode[qexp], "DFT properties"),
        ("ARC-MOF, experimental", int(a.exp.sum()), "structures", "exp", False, "refcode", a.refcode[a.exp], "pore geometry, simulated uptake"),
        ("Bio-MOF", len(T["bio"]), "records", "exp", False, "refcode", T["bio"].Refcode, "pore geometry, biocompatibility label"),
        ("MOFSimplify thermal", len(T["tsd"]), "records", "exp", True, "refcode", T["tsd"].refcode, "decomposition temperature"),
        ("WS24", len(T["ws24"]), "records", "exp", True, "refcode", T["ws24"].refcode, "water stability label"),
        ("SynMOF", len(T["syn"]), "records", "exp", True, "refcode", T["syn"].csd_refcode, "synthesis conditions"),
        ("Park synthesis", len(T["park"]), "records", "exp", True, "name + DOI", None, "synthesis conditions (text-mined)"),
        ("NIST adsorption", len(nist_iso), "isotherms", "exp", True, "name + DOI", None, "adsorption isotherms"),
        ("QMOF, hypothetical", int((~qexp).sum()), "structures", "hyp", False, "own entry", None, "DFT properties"),
        ("ARC-MOF, hypothetical", int((~a.exp).sum()), "structures", "hyp", False, "own entry", None, "pore geometry, simulated uptake"),
        ("ToBaCCo (MOFX-DB)", len(T["tob"]), "structures", "hyp", False, "own entry", None, "simulated isotherms"),
        ("Boyd–Woo", len(T["bw"]), "structures", "hyp", False, "own entry", None, "simulated CO2 uptake"),
    ]
    out = []
    for lab, n, unit, grp, meas, key, rc, what in rows:
        fams = int(family(rc).nunique()) if rc is not None else -1
        out.append(dict(source=lab, records=n, unit=unit, group=grp, measured=meas, key=key, families=fams, holds=what))
    return pd.DataFrame(out)


LONG = {"PLD": "Pore-limiting diameter", "LCD": "Largest cavity diameter"}  # table labels written out


def formula(s):
    """Subscripts for a formula in figure text: {[Co3(L)2(H2O)6]·10H2O}n -> {[Co$_{3}$(L)$_{2}$...]·10H$_{2}$O}$_n$."""
    return re.sub(r"\}n$", "}$_n$", re.sub(r"(?<=[A-Za-z)\]])(\d+)", r"$_{\1}$", s))


co2 = lambda s: s.replace("CO2", "CO$_2$")  # figure text only; the numbers file keeps plain text


def trace(T, fam):
    """Every value the public sources hold for one refcode family: (property, value, source record, method, measured?)."""
    in_fam = lambda s: family(s) == fam
    rows = []
    def add(prop, val, src, method, meas, doi=None, file=""):
        if pd.notna(val):
            rows.append(dict(property=prop, value=val, source=src, method=method, measured=meas, doi=doi, file=file))
    n_csd = int(in_fam(T["csd"].refcode).sum())
    if n_csd:
        rows.append(dict(property="Crystal structure", value=f"{n_csd} entr{'y' if n_csd == 1 else 'ies'}", source="CSD",
                         method="deposited structure", measured=True, doi=None))
    for _, r in T["c19"][in_fam(T["c19"].refcode)].iterrows():
        src = f"CoRE 2019 ({r.ASR_FSR.upper() + ' ' if isinstance(r.ASR_FSR, str) else ''}{r.refcode})"
        add("PLD", f"{r.PLD:.2f} Å", src, "Zeo++, solvent-removed structure", False, file=r.filename_x)
        add("LCD", f"{r.LCD:.2f} Å", src, "Zeo++, solvent-removed structure", False, file=r.filename_x)
    for _, r in T["c25"][in_fam(T["c25"].csd_refcode)].iterrows():
        src = f"CoRE 2025 ({r.coreid})"
        add("PLD", f"{r['PLD (Å)']:.2f} Å", src, "Zeo++, re-curated structure", False)
        add("LCD", f"{r['LCD (Å)']:.2f} Å", src, "Zeo++, re-curated structure", False)
        add("Decomposition temperature", f"{r.Thermal_stability:.0f} °C", src, "machine-learning prediction", False)
        add("Water stability", f"{r.Water_stability:.2f} (0–1 score)", src, "machine-learning prediction", False)
    for _, r in T["qmof"][in_fam(T["qmof"].refcode)].iterrows():
        src = f"QMOF ({r['name']})"
        add("PLD", f"{r['info.pld']:.2f} Å", src, "Zeo++, DFT-optimised structure", False)
        add("LCD", f"{r['info.lcd']:.2f} Å", src, "Zeo++, DFT-optimised structure", False)
        add("Band gap", f"{r['outputs.pbe.bandgap']:.2f} eV", src, "DFT (PBE functional)", False)
    for _, r in T["arc"][in_fam(T["arc"].refcode)].iterrows():
        src = f"ARC-MOF ({r.Name})"
        add("PLD", f"{r.Df:.2f} Å", src, "Zeo++", False, file=r.Name)
        add("LCD", f"{r.Di:.2f} Å", src, "Zeo++", False, file=r.Name)
        add("CO2 uptake", f"{r.post_combustion_vsa_mmol_g_uptake:.2f} mmol/g", src,
            "GCMC simulation, post-combustion conditions", False)
    for _, r in T["tsd"][in_fam(T["tsd"].refcode)].iterrows():
        src = f"MOFSimplify ({r.refcode})"
        add("PLD", f"{r['Df (Å)']:.2f} Å", src, "Zeo++, model input", False)
        add("Decomposition temperature", f"{r['assigned_T_decomp (°C)']:.0f} °C", src, "measured by TGA in the source paper", True, r.doi)
        add("Decomposition temperature", f"{r['ANN_predicted_T_decomp (°C)']:.0f} °C", src, "neural-network prediction", False)
    for _, r in T["ws24"][in_fam(T["ws24"].refcode)].iterrows():
        add("Water stability", f"class {int(r.label)} of 4", f"WS24 ({r.refcode})", "reported in the source paper", True, r.DOI)
    for _, r in T["syn"][in_fam(T["syn"].csd_refcode)].iterrows():
        parts = [f"{r.temperature_Celsius:.0f} °C" if pd.notna(r.temperature_Celsius) else None,
                 f"{r.time_h:.0f} h" if pd.notna(r.time_h) else None,
                 f"yield {r.Yield_Percent:.0f}%" if pd.notna(r.Yield_Percent) else None]
        add("Synthesis", ", ".join(p for p in parts if p) or None, f"SynMOF ({r.csd_refcode})", "text-mined from the paper", True)
    for _, r in T["bio"][in_fam(T["bio"].Refcode)].iterrows():
        add("PLD", f"{r.pore_limiting_diameter:.2f} Å", f"Bio-MOF ({r.Refcode})", "Zeo++", False)
        add("Biocompatibility", str(r.Biocompatibility), f"Bio-MOF ({r.Refcode})", "label from the dataset", False)
    order = ["Crystal structure", "PLD", "LCD", "Decomposition temperature", "Water stability", "Synthesis", "Band gap",
             "CO2 uptake", "Biocompatibility"]
    df = pd.DataFrame(rows)
    df["o"] = df.property.map(order.index)
    return df.sort_values(["o", "measured"], ascending=[True, False], kind="stable").drop(columns="o")


def refcode_sources(T):
    """The refcode column of each refcode-linked source."""
    return {"CSD": T["csd"].refcode, "CoRE 2019": T["c19"].refcode, "CoRE 2025": T["c25"].csd_refcode,
            "QMOF": T["qmof"].refcode, "ARC-MOF": T["arc"].refcode, "MOFSimplify": T["tsd"].refcode,
            "WS24": T["ws24"].refcode, "SynMOF": T["syn"].csd_refcode, "Bio-MOF": T["bio"].Refcode}


def sources_per_family(T, merge_core=False):
    """Number of families (frameworks in the framework-id run) held by 1, 2, ... of the refcode-linked sources;
    merge_core: the two CoRE MOF tables count as one database (the paper's eight)."""
    db = lambda name: "CoRE MOF" if merge_core and name.startswith("CoRE") else name
    held = pd.concat([pd.DataFrame({"f": family(c).dropna().unique(), "s": db(name)}) for name, c in refcode_sources(T).items()])
    return held.groupby("f").s.nunique().value_counts().sort_index()


def famous(T):
    """Refcode-linked sources vs name-matched records for a few well-known frameworks."""
    rc_sources = refcode_sources(T)
    out = []
    for mof, (fam, names) in FAMOUS.items():
        key = FAMILY_CODES.get(fam, {}).get("code", fam) if JOIN == "framework" else fam
        srcs = [s for s, col in rc_sources.items() if (family(col) == key).any()]
        nist = T["nist"][np.logical_or.reduce([name_match(T["nist"].material, n) for n in names])]
        park = T["park"][np.logical_or.reduce([name_match(T["park"].name, n) for n in names])]
        out.append(dict(framework=mof, family=fam, release_framework=FAMILY_CODES.get(fam, {}).get("framework_id", ""),
                        frameworks_of_family=FAMILY_CODES.get(fam, {}).get("frameworks", ""),
                        refcode_sources=", ".join(srcs) or "none",
                        nist_isotherms=len(isotherms(nist)),
                        park_records=len(park)))
    return pd.DataFrame(out)


PA, T_H, AX_H = 10.5, 12, 24        # (a) row pitch, a panel's title line, (a)'s axis label and legend (points)
PB, PAD, FS = 10.0, 3.5, 7          # trace table: row pitch, cell padding, font size (points)
C_MEAS_T, C_COMP_T = "#F6DCA6", "#C4E5F7"  # light measured / computed tints for the trace table


def sources_rows(inv):
    y = np.arange(len(inv))[::-1].astype(float)
    y[inv.group.eq("hyp").values] -= 1.0                    # room for the "Hypothetical frameworks" header
    return y, y.min() - 0.6, y.max() + 1.6


def sources_height(inv):
    _, y0, y1 = sources_rows(inv)
    return T_H + (y1 - y0) * PA + AX_H


def panel_sources(fig, inv, W, H, top, letter="a"):
    """Records per source, coloured measured/computed, grouped experimental/hypothetical, with the key each source is
    linked by. Laid out in points; `top` = distance of the panel's top edge from the top of the figure."""
    y, y0, y1 = sources_rows(inv)
    ha = (y1 - y0) * PA
    box = lambda l, b, w, h: [l / W, b / H, w / W, h / H]   # points -> figure fraction
    LEFT = 84                                               # room for the source names
    X_BARS, X_LINK, X_HOLD = 0.32, 0.50, 0.66               # axes fraction: end of the longest bar, column starts
    ax = fig.add_axes(box(LEFT, H - top - T_H - ha, W - LEFT, ha))
    ax.set_xscale("log")
    ax.set_xlim(100, 10 ** (2 + (np.log10(inv.records.max()) - 2) / X_BARS))
    ax.set_ylim(y0, y1)
    ax.barh(y, inv.records, color=[C_MEAS if m else C_COMP for m in inv.measured], height=0.62)
    tf = ax.get_yaxis_transform()                           # x in axes fraction, y in rows
    for yi, r in zip(y, inv.itertuples()):
        ax.text(r.records * 1.2, yi, f"{r.records:,} {r.unit}", va="center", fontsize=7, color=C_DARK)
        ax.text(-0.012, yi, r.source, transform=tf, ha="right", va="center", fontsize=7, color=C_DARK)
        ax.text(X_LINK, yi, link_word(r.key), transform=tf, va="center", fontsize=7, color=C_DARK)
        ax.text(X_HOLD, yi, co2(r.holds), transform=tf, va="center", fontsize=7, color=C_DARK)
    exp_top, hyp_top = y[inv.group.eq("exp").values].max(), y[inv.group.eq("hyp").values].max()
    for yy, lab in ((exp_top + 1.05, "Experimental frameworks"), (hyp_top + 1.05, "Hypothetical frameworks")):
        ax.text(0, yy, lab, transform=tf, va="center", fontsize=7, weight="bold", color=C_DARK)
    ax.text(X_LINK, exp_top + 1.05, "Linked by", transform=tf, va="center", fontsize=7, weight="bold", color=C_DARK)
    ax.text(X_HOLD, exp_top + 1.05, "Holds", transform=tf, va="center", fontsize=7, weight="bold", color=C_DARK)
    ax.set_yticks([])
    ax.set_xticks([1e2, 1e3, 1e4, 1e5, 1e6]); ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.spines[["top", "right", "left"]].set_visible(False); ax.spines["bottom"].set_bounds(100, 1e6)
    ax.grid(color=C_GRID, lw=0.5, axis="x"); ax.set_axisbelow(True)
    x6 = 4 / (np.log10(ax.get_xlim()[1]) - 2)               # axes fraction of 10^6
    ax.set_xlabel("Records per database (log scale)")
    ax.xaxis.set_label_coords(x6 / 2, -15 / ha)
    ax.legend(handles=[Patch(color=C_MEAS, label="measured data"), Patch(color=C_COMP, label="computed data")],
              loc="upper right", bbox_to_anchor=(1.0, -4 / ha), ncol=2, frameon=False, handlelength=1.2,
              handleheight=0.8, borderaxespad=0, borderpad=0, columnspacing=1.2, fontsize=7)
    fig.text(0, 1 - (top + 1) / H, letter, va="top", fontsize=9, weight="bold")
    fig.text(12 / W, 1 - (top + 1) / H, "Databases in the knowledge graph", va="top", fontsize=8)


def trace_cells(tr):
    return [["Property", "Value", "Database (record)", "How the value was obtained"]] + \
           [[co2(LONG.get(r.property, r.property)), r.value, r.source, r.method] for r in tr.itertuples()]


def trace_height(tr):
    return T_H + len(trace_cells(tr)) * PB


def panel_trace(fig, tr, W, H, top, letter, title, key=False):
    """Every value the sources hold for one refcode family, one row per value, with its source record and how it was
    obtained; the property cell is tinted measured or computed. Used for Figure 4a (fig4.py imports it)."""
    cells = trace_cells(tr)
    hb = len(cells) * PB
    ax = fig.add_axes([0, (H - top - T_H - hb) / H, 1, hb / H]); ax.axis("off")
    ax.set_xlim(0, W); ax.set_ylim(hb, 0)                   # table drawn in points
    fig.text(0, 1 - (top + 1) / H, letter, va="top", fontsize=9, weight="bold")
    fig.text(12 / W, 1 - (top + 1) / H, title, va="top", fontsize=8)
    if key:
        fig.legend(handles=[Patch(color=C_MEAS_T, label="measured"), Patch(color=C_COMP_T, label="computed")],
                   loc="upper right", bbox_to_anchor=(1.0, 1 - (top + 1.5) / H), ncol=2, frameon=False, handlelength=1.2,
                   handleheight=0.8, borderaxespad=0, borderpad=0, columnspacing=1.2, fontsize=7)
    def tw(s, bold):
        fp = FontProperties(family=style.FONT, weight="bold" if bold else "normal", size=FS)
        return TextPath((0, 0), s, prop=fp).get_extents().width
    need = np.array([max(tw(row[j], i == 0) for i, row in enumerate(cells)) + 2 * PAD for j in range(4)])
    if need.sum() > W:
        print(f"trace table needs {need.sum():.0f} pt but the figure is {W:.0f} pt wide; text will overflow")
    wid = need * W / need.sum()
    xs = np.concatenate([[0], np.cumsum(wid)])
    meas = [bool(m) for m in tr.measured]
    for i, row in enumerate(cells):
        for j, s in enumerate(row):
            if i:  # white gaps between cells; property cell tinted measured/computed
                fc = (C_MEAS_T if meas[i - 1] else C_COMP_T) if j == 0 else "#F5F5F5"
                ax.add_patch(Rectangle((xs[j] + 0.6, i * PB + 0.6), wid[j] - 1.2, PB - 1.2, fc=fc, ec="none"))
            ax.text(xs[j] + PAD, (i + 0.5) * PB, s, va="center_baseline", fontsize=FS, color=C_DARK,
                    weight="bold" if i == 0 else "normal")


def make_figure(inv, coverage, out, square=0.36, below=62, x0=2.75):
    """Figure 2: (a) the sources, (b) frameworks with two kinds of data, drawn by fig4.py's coverage panel from
    coverage_grid_numbers.md. fig4 is imported here rather than at the top so that fig4.py can import this file."""
    sys.path.insert(0, str(HERE.parent / "fig4"))
    import fig4 as f2
    counts, single = f2.read_coverage(coverage)
    W = style.DOUBLE * 72
    hb = below + (len(f2.TYPES) + 0.4) * square * 72        # grid, plus room under it for rotated labels and brackets
    top_b = sources_height(inv) + 10
    H = top_b + T_H + hb
    fig = plt.figure(figsize=(W / 72, H / 72))
    panel_sources(fig, inv, W, H, 0, "a")
    ax_b = fig.add_axes([0, 0, 1, 1])
    f2.panel_coverage(ax_b, counts, single)
    f2.place(ax_b, x0, below / 72, square, fig)             # grid origin in inches: centred with its row labels
    fig.text(0, 1 - (top_b + 1) / H, "b", va="top", fontsize=9, weight="bold")
    fig.text(12 / W, 1 - (top_b + 1) / H, join_word("Frameworks with two kinds of data (refcode families)", "Frameworks with two kinds of data"), va="top", fontsize=8)
    style.save(fig, out, "fig2")


# ------------------------------------------------------------------------------------------------------------------
# The current layout, the default (--layout new): drawn on one axes in cm, y down.
CM_PT = 2.54 / 72                                           # cm per point
GROUPS = [("Experimental, linked by CSD refcode", lambda r: r.group == "exp" and r.key == "refcode"),
          ("Experimental, linked by name and DOI", lambda r: r.group == "exp" and r.key != "refcode"),
          ("Hypothetical, own entries", lambda r: r.group == "hyp")]
SHORT = {"QMOF, experimental": "QMOF", "ARC-MOF, experimental": "ARC-MOF", "QMOF, hypothetical": "QMOF",
         "ARC-MOF, hypothetical": "ARC-MOF"}                # the group heading says which part
COL_LABELS = ["Decomposition\ntemperature", "Water\nstability", "Synthesis\nconditions", "DFT\nproperties", "Gas\nuptake",
              "Predicted\nstability", "Biocom-\npatibility"]


def cm_canvas(H, W=None):
    """A page W x H cm with one axes in cm (y down); a white rectangle makes the tight box the whole page."""
    W = W or style.DOUBLE_CM
    fig = plt.figure(figsize=(W / 2.54, H / 2.54))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, fc="white", ec="none", zorder=-10))
    return fig, ax


def cm_title(ax, y, letter, text):
    ax.text(0, y, letter, fontsize=9, weight="bold", va="top", color="black")
    ax.text(12 * CM_PT, y + 0.02, text, fontsize=8, va="top", color="black")


def cm_text_width(ax, t):
    bb = t.get_window_extent(renderer=ax.figure.canvas.get_renderer())
    return bb.width / ax.figure.dpi * 2.54


def cm_legend(ax, y, items):
    """Legend on a panel's title line, right-aligned at the right edge: (colour, label), squares 0.22 cm."""
    x = ax.get_xlim()[1]
    for col, lab in reversed(items):
        t = ax.text(x, y, lab, fontsize=7, va="center", ha="right", color=C_DARK)
        x -= cm_text_width(ax, t) + 0.08
        ax.add_patch(Rectangle((x - 0.22, y - 0.11), 0.22, 0.22, fc=col, ec="none"))
        x -= 0.22 + 0.35


def make_figure_cm(inv, coverage, out, panel_b="matrix"):
    """Figure 2, current layout: (a) bars under three group headings that say how each database is linked, the column
    'Holds'; (b) the matrix over the full width, upright column labels, a gap between measured and computed."""
    sys.path.insert(0, str(HERE.parent / "fig4"))
    import fig4 as f4
    from matplotlib.colors import LinearSegmentedColormap, LogNorm
    counts, single = f4.read_coverage(coverage)
    W = style.DOUBLE_CM
    X_NAME, X_BAR, AXW, X_HOLD, PITCH, HEAD = 4.1, 4.3, 4.6, 11.3, 0.40, 0.46
    dec = AXW / 4                                           # cm per decade, 10^2 .. 10^6
    xv = lambda v: X_BAR + (np.log10(v) - 2) * dec
    y = 0.62                                                # under the title line of (a)
    rows, heads = [], []
    for gname, sel in GROUPS:
        heads.append((y + HEAD / 2, gname.replace("linked by CSD refcode", join_word("linked by CSD refcode", "joined by framework"))))
        y += HEAD
        for r in inv.itertuples():
            if sel(r):
                rows.append((y + PITCH / 2, r)); y += PITCH
        y += 0.06
    ya_axis = y + 0.02
    yb_title = ya_axis + 1.05
    K = len(f4.TYPES); n_meas = sum(m for _, _, m in f4.TYPES)
    CH, RGAP, CGAP, X_CELL, RIGHT = 0.52, 0.18, 0.25, 4.3, W - 0.4
    CW = (RIGHT - X_CELL - CGAP) / K
    yb0 = yb_title + 0.62
    ytop = lambda i: yb0 + i * CH + (RGAP if i >= n_meas else 0)
    xleft = lambda j: X_CELL + j * CW + (CGAP if j >= n_meas else 0)
    H = ytop(K - 1) + CH + 0.12 + 2 * 0.33 + 0.05
    if panel_b == "bars":                                 # --panel-b bars: its own height
        bar_groups = bars_groups(counts, single, K)
        H = yb_title + bars_height(bar_groups)
    fig, ax = cm_canvas(H)
    # (a)
    cm_title(ax, 0, "a", "Databases in the knowledge graph")
    cm_legend(ax, 0.17, [(C_MEAS, "measured data"), (C_COMP, "computed data")])
    for d in range(2, 7):
        ax.plot([xv(10 ** d)] * 2, [heads[0][0] - HEAD / 2 + 0.05, ya_axis], color=C_GRID, lw=0.5, zorder=0)
    for yy, txt in heads:
        ax.text(X_BAR, yy, txt, fontsize=7, weight="bold", va="center", ha="left", color=C_DARK)
    ax.text(X_HOLD, heads[0][0], "Holds", fontsize=7, weight="bold", va="center", ha="left", color=C_DARK)
    for yy, r in rows:
        ax.add_patch(Rectangle((X_BAR, yy - 0.124), xv(r.records) - X_BAR, 0.248, fc=C_MEAS if r.measured else C_COMP,
                               ec="none", zorder=2))
        ax.text(X_NAME, yy, SHORT.get(r.source, r.source), fontsize=7, ha="right", va="center", color=C_DARK)
        ax.text(xv(r.records) + 0.08, yy, f"{r.records:,} {r.unit}", fontsize=7, ha="left", va="center", color=C_DARK)
        ax.text(X_HOLD, yy, co2(r.holds), fontsize=7, ha="left", va="center", color=C_DARK)
    ax.plot([X_BAR, xv(1e6)], [ya_axis, ya_axis], color=C_DARK, lw=0.6)
    for d in range(2, 7):
        ax.plot([xv(10 ** d)] * 2, [ya_axis, ya_axis + 0.07], color=C_DARK, lw=0.6)
        ax.text(xv(10 ** d), ya_axis + 0.12, f"10$^{d}$", fontsize=7, ha="center", va="top", color=C_DARK)
    ax.text(X_BAR + AXW / 2, ya_axis + 0.52, "Records per database (log scale)", fontsize=7, ha="center", va="top",
            color=C_DARK)
    # (b) same colour map and text-colour rule as before (fig4.panel_coverage)
    if panel_b == "bars":
        cm_title(ax, yb_title, "b", "What the join adds to each measured kind of data")
        panel_b_bars(ax, bar_groups, yb_title + 0.62, W)
        style.save(fig, out, "fig2")
        return fig, ax
    cm_title(ax, yb_title, "b", join_word("Frameworks with two kinds of data (refcode families)", "Frameworks with two kinds of data"))
    cmap = LinearSegmentedColormap.from_list("counts", plt.get_cmap("SpectralExtended")(np.linspace(0.5, 0.97, 256)))
    norm = LogNorm(vmin=10, vmax=max(counts.values()))
    g = 0.035
    for i in range(K):
        for j in range(i + 1):
            n = counts.get((i, j), 0)
            rgba = cmap(norm(max(n, 10))) if n else (0.93, 0.93, 0.93, 1)
            x0, y0 = xleft(j), ytop(i)
            ax.add_patch(Rectangle((x0 + g, y0 + g), CW - 2 * g, CH - 2 * g, fc=rgba, ec="none"))
            if (i, j) in single:
                ax.add_patch(Rectangle((x0 + 0.09, y0 + 0.08), CW - 0.18, CH - 0.16, fill=False, ec=f4.ink(rgba),
                                       lw=0.9, ls=(0, (2, 1.2))))
            ax.text(x0 + CW / 2, y0 + CH / 2, f"{n:,}", fontsize=7, ha="center", va="center", color=f4.ink(rgba),
                    weight="bold" if i == j else "normal")
    for i, (_, lab, _) in enumerate(f4.TYPES):
        ax.text(X_NAME, ytop(i) + CH / 2, lab, fontsize=7, ha="right", va="center", color=C_DARK)
    for j, lab in enumerate(COL_LABELS):
        ax.text(xleft(j) + CW / 2, ytop(K - 1) + CH + 0.12, lab, fontsize=7, ha="center", va="top", color=C_DARK,
                linespacing=1.15)
    line = dict(color=C_DARK, lw=0.8, solid_joinstyle="miter")
    for lo, hi, word in [(0, n_meas, "measured"), (n_meas, K, "computed")]:
        a_, b_ = ytop(lo) + 0.05, ytop(hi - 1) + CH - 0.05
        ax.plot([0.62, 0.52, 0.52, 0.62], [a_, a_, b_, b_], **line)
        ax.text(0.36, (a_ + b_) / 2, word, rotation=90, ha="center", va="center", fontsize=7, color=C_DARK, style="italic")
    style.save(fig, out, "fig2")
    return fig, ax


# ---- panel b as three bar charts (--panel-b bars, the default in run.sh): for each
# measured kind of data, the other kinds that the join puts next to it (the grid's "no, join only" cells)
BAR_KINDS = [(0, "Decomposition temperature (MOFSimplify)"), (2, "Synthesis conditions (SynMOF)"),
             (1, "Water-stability label (WS24)")]
ALSO = {0: "decomposition temperature", 1: "water-stability label", 2: "synthesis conditions", 3: "DFT properties",
        4: "simulated gas uptake", 5: "ML-predicted stability", 6: "biocompatibility label"}
BAR_HEAD, BAR_PITCH, BAR_AXIS = 0.80, 0.56, 0.95


def bars_groups(counts, single, K):
    """(heading, N, [(label, count)]) per measured kind; pairs that one database holds alone are left out."""
    out = []
    for k, head in BAR_KINDS:
        rows = []
        for j in range(K):
            if j == k:
                continue
            key = (max(k, j), min(k, j))
            if key in single:
                continue
            rows.append((f"also {ALSO[j]}", counts.get(key, 0)))
        out.append((head, counts.get((k, k), 0), sorted(rows, key=lambda r: -r[1])))
    return out


def bars_height(groups):
    return 0.62 + BAR_HEAD + max(len(r) for _, _, r in groups) * BAR_PITCH + BAR_AXIS


def panel_b_bars(ax, groups, y0, W):
    """Three small horizontal bar charts side by side: % of the kind's frameworks that also have each other kind."""
    from matplotlib import colormaps
    col = colormaps["viridis"](0.55)
    unit = join_word("refcode families", "frameworks")
    GAP = 0.55
    CWD = (W - 0.15 - 2 * GAP) / 3                       # 0.15 cm in from the left edge, room for the 0 tick
    n_rows = max(len(r) for _, _, r in groups)
    for c, (head, N, rows) in enumerate(groups):
        x0 = 0.15 + c * (CWD + GAP)
        L = CWD - 1.05                                     # track length for 0..100 %, room for the count
        xv = lambda p: x0 + p / 100 * L
        ax.text(x0, y0, head, fontsize=7, weight="bold", ha="left", va="top", color=C_DARK)
        ax.text(x0, y0 + 0.32, f"{N:,} {unit}", fontsize=7, weight="bold", ha="left", va="top", color=C_DARK)
        y = y0 + BAR_HEAD
        for lab_, n in rows:
            ax.text(x0, y, lab_, fontsize=7, ha="left", va="top", color=C_DARK)
            yb = y + 0.29
            ax.add_patch(Rectangle((x0, yb), L, 0.17, fc="#ECECEC", ec="none", zorder=1))
            pct = 100 * n / N if N else 0
            ax.add_patch(Rectangle((x0, yb), xv(pct) - x0, 0.17, fc=col, ec="none", zorder=2))
            ax.text(xv(pct) + 0.07, yb + 0.085, f"{n:,}", fontsize=7, ha="left", va="center", color=C_DARK)
            y += BAR_PITCH
        y_axis = y0 + BAR_HEAD + n_rows * BAR_PITCH + 0.02
        ax.plot([xv(0), xv(100)], [y_axis, y_axis], color=C_DARK, lw=0.6)
        for p in (0, 50, 100):
            ax.plot([xv(p)] * 2, [y_axis, y_axis + 0.07], color=C_DARK, lw=0.6)
            ax.text(xv(p), y_axis + 0.12, f"{p}", fontsize=7, ha="center", va="top", color=C_DARK)
        ax.text(xv(50), y_axis + 0.5, f"% of these {unit}", fontsize=7, ha="center", va="top", color=C_DARK)


BARS_B = '(b) For the experimental frameworks with each measured kind of data, the share that also has each other kind of data from another database, joined through the framework ID; the number of frameworks is printed at each bar. ML-predicted stability is not shown for the decomposition temperature because both come from MOFSimplify.'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv-dir", required=True, type=Path, help="folder with the 13 tables (release_ext/export_tables.py)")
    ap.add_argument("--family", default="HEBJAB", help="CSD refcode family to trace (Figure 4a)")
    ap.add_argument("--coverage", type=Path, default=HERE / "coverage_grid_numbers.md")
    ap.add_argument("--out", default=HERE, type=Path)
    ap.add_argument("--panel-b", choices=["matrix", "bars"], default="matrix",
                    help="panel b, new layout: the matrix of pairs of kinds of data (default) or, per measured kind, "
                         "bars for the other kinds that the join adds")
    ap.add_argument("--layout", choices=["new", "old"], default="new",
                    help="new: the current layout (default); old: the earlier layout")
    ap.add_argument("--join", choices=["family", "framework"], default="family",
                    help="framework: tables from release_ext/by_framework.py (refcodes replaced by framework codes); "
                         "labels say frameworks, --family is a framework code")
    ap.add_argument("--family-codes", type=Path, default=None,
                    help="--join framework: family_codes.tsv from release_ext/by_framework.py (refcode family -> framework)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    global JOIN
    JOIN = a.join
    if a.family_codes and a.family_codes.exists():
        FAMILY_CODES.update({r.family: dict(code=r.code, framework_id=str(r.framework_id), frameworks=str(r.frameworks))
                             for r in pd.read_csv(a.family_codes, sep="\t", dtype=str).itertuples()})
    T = load(a.csv_dir)
    fam6 = a.family.upper()[:6]
    inv, tr, fm = inventory(T), trace(T, fam6), famous(T)
    nm = T["ws24"][family(T["ws24"].refcode) == fam6]["common name"].dropna()
    if a.layout == "new":
        make_figure_cm(inv, a.coverage, a.out, panel_b=a.panel_b)
    else:
        make_figure(inv, a.coverage, a.out)
    # the trace for Figure 4a: public values only (the CSD row gives only the number of entries)
    of = {v["code"]: (k, v) for k, v in FAMILY_CODES.items()}.get(fam6) if JOIN == "framework" else None
    label = (f"framework {of[1]['framework_id']} (refcode family {of[0]})" if of else
             f"framework {fam6}" if JOIN == "framework" else f"refcode family {fam6}")
    tr.assign(family=fam6, name=nm.iloc[0] if len(nm) else "", label=label).to_csv(a.out / f"trace_{fam6}.csv", index=False)

    exp = inv[inv.group.eq("exp")]
    refcols = (T["csd"].refcode, T["c19"].refcode, T["c25"].csd_refcode, T["qmof"].refcode, T["arc"].refcode,
               T["tsd"].refcode, T["ws24"].refcode, T["syn"].csd_refcode, T["bio"].Refcode)
    n_fams = int(pd.concat([family(c) for c in refcols]).nunique())
    full = pd.concat([c.astype(str).str.strip().str.upper() for c in refcols])   # the same columns, exact refcodes
    n_refs = int(full[full.str.match(REFCODE)].nunique())
    pld = tr[tr.property.eq("PLD")]
    lines = ["# Figure 2 numbers", "", "## (a) Sources", "",
             f"| Source | Records | Experimental or hypothetical | Data | Linked by | {join_word('Refcode families', 'Frameworks')} | Holds |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {r.source} | {r.records:,} {r.unit} | {'experimental' if r.group == 'exp' else 'hypothetical'} | "
              f"{'measured' if r.measured else 'computed'} | {link_word(r.key)} | {'' if r.families < 0 else f'{r.families:,}'} | {r.holds} |"
              for r in inv.itertuples()]
    lines += ["", join_word(f"Refcode families across all refcode-linked sources: {n_fams:,} ({n_refs:,} exact refcodes).",
                       f"Frameworks across all sources joined by framework: {n_fams:,}."), "",
              # the heading keeps "Trace of refcode family" so that compare_figure_numbers.py leaves the section out
              (f"## Trace of refcode family {fam6} (Figure 4a, drawn by fig4.py from trace_{fam6}.csv)" if JOIN != "framework" else
               f"## Trace of refcode family {of[0]}, framework {fam6} (Figure 4a, drawn by fig4.py from trace_{fam6}.csv)" if of else
               f"## Trace of refcode family of framework {fam6} (Figure 4a, drawn by fig4.py from trace_{fam6}.csv)"), "", "| Property | Value | Source (record) | How obtained | DOI |", "|---|---|---|---|---|"]
    lines += [f"| {LONG.get(r.property, r.property)} | {r.value} | {r.source} | {r.method} | {r.doi if isinstance(r.doi, str) else ''} |" for r in tr.itertuples()]
    spf, spf8 = sources_per_family(T), sources_per_family(T, merge_core=True)
    lines += ["", f"## {join_word('Refcode families', 'Frameworks')} by the number of refcode-linked sources holding them", "",
              f"Out of the {len(refcode_sources(T))} refcode-linked tables ({', '.join(refcode_sources(T))}); last column: "
              "the two CoRE MOF tables counted as one database (8 databases).", "",
              f"| Sources | {join_word('Families', 'Frameworks')}, 9 tables | {join_word('Families', 'Frameworks')}, 8 databases |",
              "|---|---|---|"]
    lines += [f"| {k} | {spf.get(k, 0):,} | {spf8.get(k, 0):,} |" for k in sorted(set(spf.index) | set(spf8.index))]
    lines += ["", "## Well-known frameworks: linked by refcode, or only by name", "",
              "Name matches include composites and modified forms (e.g. 'HKUST-1@PS'), so they are upper bounds.", "",
              "| Framework | Refcode family | Sources holding the family | NIST isotherms by name | Park records by name |",
              "|---|---|---|---|---|"]
    if JOIN == "framework":
        lines[-2:] = ["The sources hold the release framework with most of the family's CSD entries; the last column gives how "
                      "many frameworks hold the family's CSD entries.", "",
                      "| Framework | Refcode family | Sources holding its framework | NIST isotherms by name | "
                      "Park records by name | Frameworks holding the family |", "|---|---|---|---|---|---|"]
        lines += [f"| {r.framework} | {r.family} | {r.refcode_sources} | {r.nist_isotherms:,} | {r.park_records:,} | "
                  f"{r.frameworks_of_family} |" for r in fm.itertuples()]
    else:
        lines += [f"| {r.framework} | {r.family} | {r.refcode_sources} | {r.nist_isotherms:,} | {r.park_records:,} |"
                  for r in fm.itertuples()]
    n_src = tr.source.str.split(" [(]").str[0].nunique()
    panel_b = a.panel_b if a.layout == "new" else "matrix"
    lines += ["", "## How to read it", "",
              "(a) One bar per source; the length is the number of records (log scale). Orange sources hold measured data, "
              "blue ones computed data. The top block holds real (experimental) frameworks, the bottom block hypothetical ones. "
              "'Linked by' is the identifier the graph uses to join that source to the others. Hypothetical structures are not "
              "joined to anything: each stays its own entry (source + entry name). Their MOFids are only compared as a check "
              "for hypotheticals that were later made.",
              (BARS_B if panel_b == "bars" else
               join_word("(b) Number of experimental frameworks (refcode families) that have both kinds of data, the row's and the "
                         "column's; drawn by fig4.py's coverage panel from coverage_grid_numbers.md.",
                         "(b) Number of experimental frameworks that have both kinds of data, the row's and the "
                         "column's; drawn by fig4.py's coverage panel from coverage_grid_numbers.md.")),
              f"Figure 4a (trace): every value the sources hold for one compound. Each row is one value, with the source record "
              f"it came from and how it was obtained. Orange rows are measured, blue rows computed.", "",
              "## Caption draft", "",
              f"(a) The {len(inv) - 2} sources in the knowledge graph (QMOF and ARC-MOF split into their experimental and "
              f"hypothetical parts), with the number of records, the kind of data and the identifier used to join them; "
              + join_word(f"experimental sources are joined by Cambridge Structural Database (CSD) refcode ({n_fams:,} refcode families). ",
                          f"experimental sources are joined through the framework ID of the release ({n_fams:,} frameworks). ")
              + (BARS_B if panel_b == "bars" else
                 join_word("(b) Number of experimental frameworks (refcode families) that have both kinds of data (log colour scale); the "
                           "diagonal gives the number with each kind. Only the dashed square comes from a single source; every other square "
                           "off the diagonal needs two sources joined by refcode.",
                           "(b) Number of experimental frameworks that have both kinds of data (log colour scale); the "
                           "diagonal gives the number with each kind. Only the dashed square comes from a single source; every other square "
                           "off the diagonal needs two sources joined through the framework ID.")), "",
              f"Figure 4a (trace of {fam6}): the {join_word('family', 'framework')} appears in {n_src} sources"
              + (f" and has {len(pld)} pore-limiting diameters between "
                 f"{pld.value.str.extract(r'([0-9.]+)')[0].astype(float).min():.2f} and "
                 f"{pld.value.str.extract(r'([0-9.]+)')[0].astype(float).max():.2f} Å, computed on different versions of the "
                 f"structure" if len(pld) else "") + ".", ""]
    (a.out / "fig2_numbers.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nWrote {a.out}/fig2.pdf, fig2.tiff, fig2.png, fig2_numbers.md, trace_{fam6}.csv  font {style.FONT}")


if __name__ == "__main__":
    main()
