"""SI figure: simulated CO2 uptake in pores that CO2 cannot enter, label fig:si-closed-pores.

Why: five UiO-66 variants in ARC-MOF passed the 'clearly higher simulated uptake' test of the use case (section 2.5)
although their largest free sphere (Zeo++ Df) is 1.9-3.2 A, smaller than the kinetic diameter of CO2 (3.3 A), and their
accessible surface area is 0. GCMC inserts molecules anywhere the energy allows, including cavities behind windows
too narrow for the molecule, unless such pockets are blocked. The use case therefore also requires open pores (C3).

(a) UiO-66 (hofmann picture of RUBTAK03) next to its variant with every BDC replaced by a cyclobutyl-fused methyl-BDC
    (ARC-MOF DB1-Uio66Zr-irmof6_A_No4; the DB1 name token irmof6 hides the methyl, MOFid shows it): largest cavity (Di), largest free sphere (Df, dashed line at 3.3 A) and
    simulated post-combustion CO2 uptake, side by side.
(b) All ARC-MOF records: simulated CO2 uptake against the largest free sphere (hexbin, log counts), the 3.3 A line,
    the UiO-66 record (red star) and the UiO-66 variants that pass the uptake test with closed pores (teal; one point per
    structure, read from candidates.csv).

Run from the top folder, after recommend.py (candidates.csv) and the UiO-66 picture:
    cd paper
    /mnt/d/CCDC/ccdc-software/csd-python-api/miniconda/python.exe "$(wslpath -w structures/export_cif.py)" RUBTAK03
    ~/.venvs/xyzrender/bin/python structures/render_mof.py structures/cif/RUBTAK03.cif --axis a --width 42 --depth 2
    ~/.venvs/mof/bin/python figures/si_fig4/si_fig4.py
Writes si_fig4.{pdf,tiff,png} and si_fig4_numbers.md next to this script.
"""
import argparse
from pathlib import Path

import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import style  # Arial/Helvetica, text 7 pt or larger, RSC column widths (figures/style.py)

HERE = Path(__file__).resolve().parent
STACK = HERE.parents[1]
C_DARK, C_MID = "#2D2D2D", "#7A7A7A"
C_EXP, C_HYP, C_DEC = "#d1495b", "#9a9a9a", "#21918c"      # as fig6.py (use case)
CO2_D = 3.3                                               # kinetic diameter of CO2 (A)
UPTAKE = "post_combustion_vsa_mmol_g_uptake"
ANCHOR = "DB1-Uio66Zr-BDC_A-NiC4_No1"                     # the ARC-MOF record of UiO-66 (anchor position of RUBTAK03)
VARIANT = "DB1-Uio66Zr-irmof6_A_No4"                      # shown in (a)
FALLBACK = ["DB1-Uio66Zr-irmof6_A_No4", "DB1-Uio66Zr-irmof6_A_No8", "DB1-Uio66Zr-irmof8_A_No19",
            "DB1-Uio66Zr-irmof8_A_No20", "DB1-Uio66Zr-irmof20_A_No13"]   # the earlier five, if candidates.csv is older


def show(fig, rect, path, missing):
    ax = fig.add_axes(rect); ax.axis("off")
    if path.exists():
        ax.imshow(plt.imread(path)); ax.set_aspect("equal")
    else:
        ax.text(0.5, 0.5, missing, ha="center", va="center", fontsize=7, color=C_MID, transform=ax.transAxes)
        ax.add_patch(plt.Rectangle((0, 0), 1, 1, fill=False, ec=C_MID, lw=0.5, ls=":", transform=ax.transAxes))


def pair_bars(fig, rect, vals, title, cut=None, cutlab=""):
    """Two bars, UiO-66 (red) and the variant (teal), value above each."""
    ax = fig.add_axes(rect)
    ax.bar([0, 1], vals, 0.62, color=[C_EXP, C_DEC], lw=0)
    for x, v in zip([0, 1], vals):
        ax.text(x, v, f"{v:.1f}" if v < 10 else f"{v:.0f}", ha="center", va="bottom", fontsize=7, color=C_DARK)
    ax.set_xticks([0, 1]); ax.set_xticklabels([])
    ax.set_title(title, loc="left", fontsize=7, color=C_DARK, pad=2)
    top = max(vals) * 1.3 if cut is None else max(max(vals), cut) * 1.3
    ax.set_ylim(0, top); ax.set_yticks([0, int(top // 2 // 1) or 1] if top < 6 else [0, int(top // 2)])
    if cut is not None:
        ax.axhline(cut, color=C_DARK, lw=0.6, ls=(0, (3, 2)))
        ax.text(1.45, cut, cutlab, ha="right", va="bottom", fontsize=7, color=C_DARK)
    ax.tick_params(axis="y", labelsize=7, width=0.6, length=2); ax.tick_params(axis="x", length=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    R = STACK / "results"
    ap.add_argument("--arc", type=Path, default=R / "inputs_2026-10-27/arc_mof_exp_final.csv", help="frozen ARC-MOF table")
    ap.add_argument("--candidates", type=Path, default=R / "realised_hyp/candidates.csv")
    ap.add_argument("--mof-picture", type=Path, default=R / "structures/RUBTAK03_hofmann.png")
    ap.add_argument("--linkers", type=Path, default=HERE.parent / "fig6", help="folder with linker_BDC.png, linker_irmof6me.png (linkers.py)")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--name", default="si_fig4")
    a = ap.parse_args()

    A = pd.read_csv(a.arc, usecols=["Name", "Di", "Df", "gASA", UPTAKE], low_memory=False).drop_duplicates("Name")
    for col in ("Di", "Df", "gASA", UPTAKE):
        A[col] = pd.to_numeric(A[col], errors="coerce")
    A = A[A.Df.notna() & A[UPTAKE].notna()].set_index("Name")
    closed = A.Df < CO2_D

    # the UiO-66 variants that pass the uptake test with closed pores (from candidates.csv when it has the columns)
    five = FALLBACK
    if a.candidates.exists():
        c = pd.read_csv(a.candidates)
        if {"C3_uptake_only", "pores_open"} <= set(c.columns):
            m = c.entry.str.startswith("DB1-Uio66Zr", na=False) & (c.C3_uptake_only == True) & (c.pores_open == False)
            five = sorted(set(c.entry[m])) or FALLBACK                   # one entry per structure (rows are per anchor refcode)
    five = [e for e in five if e in A.index]
    anc, var = A.loc[ANCHOR], A.loc[VARIANT]

    fig = plt.figure(figsize=(style.DOUBLE, 2.7))
    # ---- (a) pictures and paired bars
    DY = 0.155   # picture and label moved down together, centred between the linker tops and the bar bottoms
    show(fig, [0.03, 0.50 - DY, 0.21, 0.45], a.mof_picture, "UiO-66 picture\n(run the scripts)")
    fig.text(0.135, 0.47 - DY, "UiO-66, made (RUBTAK03)", ha="center", va="top", fontsize=7, color=C_EXP, weight="bold")
    # the two linker pictures at one true scale: xyzrender fits each molecule to its canvas, so the
    # pictures are resampled to a common number of pixels per angstrom (drawn width / atom extent in the xyz next to them)
    # and cut to one common box; drawn in equal axes they then share a scale.
    L2 = [a.linkers / "linker_BDC.png", a.linkers / "linker_irmof6me.png"]
    if all(p.exists() and p.with_suffix(".xyz").exists() for p in L2):
        from scipy.ndimage import zoom
        def content(im):
            m = im[..., :3].min(-1) < 0.97
            r, c = np.where(m); return r.min(), r.max(), c.min(), c.max()
        ims, ppa = [], []
        for p in L2:
            im = plt.imread(p)[..., :3]; X = np.array([[float(v) for v in l.split()[1:4]] for l in p.with_suffix(".xyz").read_text().splitlines()[2:] if l.strip()])
            r0, r1, c0, c1 = content(im); ims.append(im); ppa.append((c1 - c0) / float(np.ptp(X[:, 0])))
        t = min(ppa)
        ims = [np.clip(np.dstack([zoom(im[..., k], t / s_, order=1) for k in range(3)]), 0, 1) if abs(s_ / t - 1) > 0.02 else im for im, s_ in zip(ims, ppa)]
        bx = [content(im) for im in ims]; hh, ww = max(b[1] - b[0] for b in bx) + 40, max(b[3] - b[2] for b in bx) + 40
        for p, im, b in zip(L2, ims, bx):
            out = np.ones((hh, ww, 3)); sub = im[b[0]:b[1] + 1, b[2]:b[3] + 1]
            o0, o1 = (hh - sub.shape[0]) // 2, (ww - sub.shape[1]) // 2; out[o0:o0 + sub.shape[0], o1:o1 + sub.shape[1]] = sub
            plt.imsave(a.out / f"_scaled_{p.stem}.png", out)
        L2 = [a.out / f"_scaled_{p.stem}.png" for p in L2]
    show(fig, [0.27, 0.60, 0.11, 0.34], L2[0], "BDC")        # linker row raised: the two-line
    fig.text(0.325, 0.585, "BDC", ha="center", va="top", fontsize=7, color=C_EXP, weight="bold")
    fig.text(0.395, 0.77, "→", ha="center", va="center", fontsize=9, color=C_DARK)
    show(fig, [0.41, 0.60, 0.11, 0.34], L2[1], "cyclobutyl-fused\nmethyl-BDC")   # label ran into the bar titles
    fig.text(0.465, 0.585, "cyclobutyl-fused\nmethyl-BDC", ha="center", va="top", fontsize=7, color=C_DEC, weight="bold")
    pair_bars(fig, [0.285, 0.13, 0.06, 0.27], [anc.Di, var.Di], "largest\ncavity (Å)")
    pair_bars(fig, [0.385, 0.13, 0.06, 0.27], [anc.Df, var.Df], "largest free\nsphere (Å)", cut=CO2_D, cutlab="CO$_2$")
    pair_bars(fig, [0.485, 0.13, 0.06, 0.27], [anc[UPTAKE], var[UPTAKE]], "simulated CO$_2$\n(mmol g$^{-1}$)")
    # the note under the UiO-66 picture was removed; the sentence goes into the caption
    # ---- (b) all ARC-MOF
    ax = fig.add_axes([0.665, 0.16, 0.25, 0.64])            # top at 0.80: the legend sits above the axes
    up = A[UPTAKE].clip(lower=0.01)
    hb = ax.hexbin(A.Df, up, gridsize=70, yscale="log", bins="log", cmap="Greys", mincnt=1, lw=0, rasterized=True,
                   extent=(0, 20, -2, 1.2))
    ax.axvline(CO2_D, color=C_DARK, lw=0.6, ls=(0, (3, 2)))
    ax.text(CO2_D + 0.3, 0.013, "CO$_2$ 3.3 Å", fontsize=7, color=C_DARK, ha="left", va="bottom")
    F = A.loc[five]
    ax.scatter(F.Df, F[UPTAKE].clip(lower=0.01), s=16, color=C_DEC, ec="white", lw=0.4, zorder=4, label="UiO-66 variants, closed pores")
    ax.scatter([anc.Df], [anc[UPTAKE]], s=50, marker="*", color=C_EXP, ec=C_DARK, lw=0.4, zorder=5, label="UiO-66")
    ax.scatter([var.Df], [var[UPTAKE]], s=45, facecolor="none", ec=C_DARK, lw=0.8, zorder=5)
    ax.set_xlim(0, 20); ax.set_ylim(0.01, 15)
    ax.set_yticks([0.01, 0.1, 1, 10]); ax.set_yticklabels(["0.01", "0.1", "1", "10"]); ax.minorticks_off()
    ax.set_xlabel("largest free sphere, Df (Å)"); ax.set_ylabel("simulated CO$_2$ uptake (mmol g$^{-1}$)")
    ax.tick_params(labelsize=7, width=0.6, length=2)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, fontsize=7, handletextpad=0.2, borderaxespad=0.2)   # above the axes: inside, the star handle sat on the data cloud
    cax = fig.add_axes([0.925, 0.16, 0.012, 0.64])            # explicit colourbar axes keep the label inside 17.1 cm
    cb = fig.colorbar(hb, cax=cax); cb.set_label("records", fontsize=7); cb.ax.tick_params(labelsize=7, width=0.6, length=2)
    cb.outline.set_linewidth(0.6)
    fig.text(0.01, 0.97, "a", fontsize=9, weight="bold", va="top"); fig.text(0.60, 0.97, "b", fontsize=9, weight="bold", va="top")
    style.save(fig, a.out, a.name)

    # ---- numbers
    med_c, med_o = A[UPTAKE][closed].median(), A[UPTAKE][~closed].median()
    top = A[UPTAKE] >= A[UPTAKE].quantile(0.9)
    L = ["# SI closed-pores figure numbers", "", f"Inputs: {a.arc}, {a.candidates}", "",
         f"- ARC-MOF records with Df and simulated post-combustion uptake: {len(A):,}",
         f"- largest free sphere below {CO2_D} A (closed to CO2): {closed.sum():,} ({100 * closed.mean():.1f}%); "
         f"of these with gASA 0: {(A.gASA[closed] == 0).sum():,} ({100 * (A.gASA[closed] == 0).mean():.0f}%)",
         f"- median simulated uptake: closed {med_c:.2f}, open {med_o:.2f} mmol/g",
         f"- among the top tenth by simulated uptake (>= {A[UPTAKE].quantile(0.9):.2f} mmol/g): closed {(closed & top).sum():,} of {top.sum():,} "
         f"({100 * (closed & top).sum() / top.sum():.1f}%)",
         "", "## (a) UiO-66 and its cyclobutyl-fused BDC variant", "",
         "| record | Di (A) | Df (A) | gASA (m2/g) | simulated CO2 (mmol/g) |", "|---|---:|---:|---:|---:|",
         f"| {ANCHOR} (UiO-66) | {anc.Di:.2f} | {anc.Df:.2f} | {anc.gASA:.0f} | {anc[UPTAKE]:.2f} |",
         f"| {VARIANT} | {var.Di:.2f} | {var.Df:.2f} | {var.gASA:.0f} | {var[UPTAKE]:.2f} |",
         "", "## (b) the UiO-66 variants that pass the uptake test with closed pores", "",
         "| entry | Di (A) | Df (A) | gASA | simulated CO2 (mmol/g) | ratio to UiO-66 |", "|---|---:|---:|---:|---:|---:|"]
    L += [f"| {e} | {r.Di:.2f} | {r.Df:.2f} | {r.gASA:.0f} | {r[UPTAKE]:.2f} | {r[UPTAKE] / anc[UPTAKE]:.2f} |" for e, r in F.iterrows()]
    (a.out / f"{a.name}_numbers.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
