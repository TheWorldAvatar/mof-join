"""Figure 5 of the paper: experimental and hypothetical structures in one design space.

Run from the top folder, after anchors/full_kernel_map.py (coords.csv.gz), and uptake.py, pores.py and shares.py in
this folder (uptake.csv.gz, geometry_pores.csv.gz, shares_numbers.md):
    ~/.venvs/mof/bin/python figures/fig5/fig5.py

(a) The kernel PCovR map of all ARC-MOF structures (public ARC-MOF data), coloured by simulated CO2 working capacity
    for post-combustion capture (median per hexagon). The map was fitted to this and three other simulated uptakes,
    so the colour changes smoothly across it. Read from results/full_kernel_map/{coords,uptake}.csv.gz.
(b) The same map: hypothetical structures as grey density, experimental records (DB12 + DB14) in red on top.
(c) Share of structures by metal, experimental against hypothetical, read from the aggregate table in
    shares_numbers.md (counts and percentages only; CSD licence). Metals go with map axis 2.
(d) Largest cavity diameter (Zeo++ Di) of the structures on the map, experimental against hypothetical, from
    geometry_pores.csv.gz. Pore size goes with map axis 1. Nets do not follow either axis, so the
    net shares are a separate Supporting Information figure, fig5_si_nets.
Writes fig5.{pdf,tiff,png} (double column, 17.1 cm) and fig5_si_nets.{pdf,tiff,png} (single column) with style.save,
and fig5_numbers.md, next to this script.
"""
import argparse, re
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
C_EXP, C_HYP = "#d1495b", "#9a9a9a"  # red islands on a grey sea, as in the table-of-contents graphic


def share_table(path, first):
    """Rows (category, experimental %, hypothetical %) of the markdown table whose header starts with `first`."""
    lines = path.read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(lines) if re.match(rf"\|\s*{first}\s*\|\s*Experimental\s*\|", l))
    rows = []
    for l in lines[i + 2:]:
        if not l.startswith("|"):
            break
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        rows.append((c[0], float(c[1]), float(c[2])))
    return rows


def map_extent(C):
    """Limits as in full_map_onecol.py: keep 99.98% of all structures and 99.8% of the experimental ones."""
    Z, exp = C[["x", "y"]].to_numpy(), C.experimental.to_numpy(bool)
    lo = np.minimum(np.percentile(Z, 0.01, 0), np.percentile(Z[exp], 0.1, 0))
    hi = np.maximum(np.percentile(Z, 99.99, 0), np.percentile(Z[exp], 99.9, 0))
    pad = 0.03 * (hi - lo)
    return (lo[0] - pad[0], hi[0] + pad[0], lo[1] - pad[1], hi[1] + pad[1])


def map_axes(ax, ext, ylabel=True):
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
    ax.set_xlabel("map axis 1: more open space →")
    if ylabel:
        ax.set_ylabel("map axis 2: metal-node chemistry")
    for s in ax.spines.values():
        s.set_linewidth(0.6)


def panel_uptake(ax, cax, C, ext):
    """Simulated CO2 working capacity, post-combustion: median per hexagon (3 or more structures) over the structures that have it."""
    D = C[np.isfinite(C.co2_post_combustion)]
    vmax = float(np.ceil(np.percentile(D.co2_post_combustion, 99) * 2) / 2)
    hb = ax.hexbin(D.x, D.y, C=D.co2_post_combustion, reduce_C_function=np.median, gridsize=90, extent=ext,
                   cmap="viridis", vmin=0, vmax=vmax, mincnt=3, lw=0, rasterized=True)  # hexagons with 3 or more
    map_axes(ax, ext)
    cb = plt.colorbar(hb, cax=cax, extend="max")
    cb.set_label("simulated CO$_2$ working capacity (mmol g$^{-1}$)", fontsize=7, color=C_DARK)
    cb.ax.tick_params(labelsize=7, width=0.6, length=2)
    cb.outline.set_linewidth(0.6)
    return len(D), vmax


def panel_map(ax, C, ext):
    Z, exp = C[["x", "y"]].to_numpy(), C.experimental.to_numpy(bool)
    ax.hexbin(Z[~exp, 0], Z[~exp, 1], gridsize=90, extent=ext, bins="log", cmap="Greys", mincnt=1, lw=0,
              rasterized=True)
    ax.scatter(Z[exp, 0], Z[exp, 1], s=0.6, c=C_EXP, lw=0, alpha=0.85, rasterized=True)
    nfam = C.entry[exp].str.split("-", n=1).str[1].str[:6].str.upper().nunique()
    ax.text(0.03, 0.97, "grey: hypothetical", transform=ax.transAxes, va="top", fontsize=7, color=C_DARK)
    ax.text(0.03, 0.905, "red: experimental", transform=ax.transAxes, va="top", fontsize=7, color=C_EXP)
    map_axes(ax, ext, ylabel=False)
    outside = ((Z[:, 0] < ext[0]) | (Z[:, 0] > ext[1]) | (Z[:, 1] < ext[2]) | (Z[:, 1] > ext[3]))
    return int((~exp).sum()), int(exp.sum()), int(nfam), int(outside[~exp].sum()), int(outside[exp].sum())


def panel_bars(ax, rows, title):
    rows = rows[::-1]  # most common at the top
    y = np.arange(len(rows))
    h = 0.38
    ax.barh(y + h / 2, [r[1] for r in rows], h, color=C_EXP, lw=0, label="experimental")
    ax.barh(y - h / 2, [r[2] for r in rows], h, color=C_HYP, lw=0, label="hypothetical")
    ax.set_yticks(y)
    ax.set_yticklabels([r[0].replace("two or more metals", "mixed metals") for r in rows], fontsize=7)
    ax.set_xlabel("share of structures (%)")
    ax.set_title(title, loc="left", fontsize=7.5, color=C_DARK)
    ax.tick_params(axis="y", length=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    xmax = max(max(r[1], r[2]) for r in rows)
    ax.set_xlim(0, xmax * 1.08)
    for k, r in enumerate(rows):  # label the long bars at their end
        for v, dy in ((r[1], h / 2), (r[2], -h / 2)):
            if v >= 0.25 * xmax:
                ax.text(v + 0.01 * xmax, k + dy, f"{v:.0f}", va="center", fontsize=7, color=C_DARK)


def panel_pores(ax, C):
    """Largest cavity diameter, share of structures per 1 A bin; 30 A or more in the last bin; dashed lines = medians."""
    exp = C.experimental.astype(bool).to_numpy()
    bins = np.arange(0, 31, 1.0)
    out = []
    for mask, col, lab in ((~exp, C_HYP, "hypothetical"), (exp, C_EXP, "experimental")):
        v = C.Di[mask].dropna().to_numpy()
        w = np.full(len(v), 100 / len(v))
        vc = np.clip(v, 0, bins[-1] - 1e-6)
        ax.hist(vc, bins=bins, weights=w, histtype="stepfilled", color=col, alpha=0.35, lw=0)
        ax.hist(vc, bins=bins, weights=w, histtype="step", color=col, lw=1.0, label=lab)
        med = float(np.median(v))
        ax.axvline(med, color=col, lw=0.8, ls=(0, (3, 2)))
        out.append((lab, len(v), med, *np.percentile(v, [10, 90])))
    ymax = ax.get_ylim()[1] * 1.12
    for lab, n, med, p10, p90 in out:
        col = C_EXP if lab == "experimental" else C_HYP
        ax.text(med + 0.5, ymax * (0.95 if lab == "experimental" else 0.80), f"median {med:.1f} Å", fontsize=7, va="top",
                color=col if lab == "experimental" else C_DARK, bbox=dict(fc="white", ec="none", pad=0.4))
    ax.set_xlim(0, bins[-1]); ax.set_ylim(0, ymax)
    ax.set_xticks(np.arange(0, 31, 5)); ax.set_xticklabels([*map(str, range(0, 30, 5)), "30+"])
    ax.set_xlabel("largest cavity diameter (Å)")
    ax.set_ylabel("share of structures (%)")
    ax.set_title("Pore size (structures on the map)", loc="left", fontsize=7.5, color=C_DARK)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="center right", frameon=False, fontsize=7, handlelength=1.2)
    return out


def uptake_numbers(C):
    """Where the experimental records sit on the uptake scale (aggregates of public ARC-MOF values)."""
    y, exp = C.co2_post_combustion, C.experimental.astype(bool)
    q90 = np.nanpercentile(y, 90)
    rho_x = C[["x", "co2_post_combustion"]].corr("spearman").iloc[0, 1]
    rho_y = C[["y", "co2_post_combustion"]].corr("spearman").iloc[0, 1]
    return [f"- uptake known for {y[exp].notna().sum():,} of {exp.sum():,} experimental and {y[~exp].notna().sum():,} of "
            f"{(~exp).sum():,} hypothetical records",
            f"- median uptake: experimental {y[exp].median():.2f}, hypothetical {y[~exp].median():.2f} mmol/g",
            f"- top 10% of all structures (above {q90:.2f} mmol/g): {(y[exp].dropna() > q90).mean():.0%} of experimental, "
            f"{(y[~exp].dropna() > q90).mean():.0%} of hypothetical records",
            f"- Spearman rho of uptake with map axis 1: {rho_x:+.2f}; with axis 2: {rho_y:+.2f}"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--coords", type=Path, default=STACK / "results/full_kernel_map/coords.csv.gz")
    ap.add_argument("--uptake", type=Path, default=STACK / "results/full_kernel_map/uptake.csv.gz")
    ap.add_argument("--pores", type=Path, default=STACK / "results/full_kernel_map/geometry_pores.csv.gz")
    ap.add_argument("--shares", type=Path, default=HERE / "shares_numbers.md")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--name", default="fig5")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    C = pd.read_csv(a.coords, usecols=["entry", "x", "y", "experimental"])
    C = C.merge(pd.read_csv(a.uptake, usecols=["entry", "co2_post_combustion"]), on="entry", how="left")
    C = C.merge(pd.read_csv(a.pores, usecols=["entry", "Di"]), on="entry", how="left")
    metals, nets = share_table(a.shares, "Metal"), share_table(a.shares, "Net")

    # two rows: the two maps on top (same limits); metals (axis 2) and pore size (axis 1) below
    fig = plt.figure(figsize=(style.DOUBLE, 5.2))
    ax_a = fig.add_axes([0.065, 0.50, 0.36, 0.47])
    cax = fig.add_axes([0.435, 0.53, 0.012, 0.41])
    ax_b = fig.add_axes([0.6, 0.50, 0.36, 0.47])
    ax_c = fig.add_axes([0.115, 0.06, 0.31, 0.33])
    ax_d = fig.add_axes([0.62, 0.06, 0.34, 0.33])
    ext = map_extent(C)
    n_up, vmax = panel_uptake(ax_a, cax, C, ext)
    n_hyp, n_exp, nfam, out_h, out_e = panel_map(ax_b, C, ext)
    panel_bars(ax_c, metals, "Metal")
    pores = panel_pores(ax_d, C)
    ax_c.legend(loc="lower right", frameon=False, fontsize=7, handlelength=1.0, borderaxespad=0.1)
    for ax, t, top in ((ax_a, "a", 0.995), (ax_b, "b", 0.995), (ax_c, "c", 0.43), (ax_d, "d", 0.43)):
        x0 = ax.get_position().x0
        fig.text(x0 - (0.05 if ax in (ax_a, ax_b) else 0.1 if ax is ax_c else 0.07), top, t, fontsize=9, weight="bold", va="top")
    style.save(fig, a.out, a.name)

    # Supporting Information: net shares on their own (single column)
    fig_si, ax_si = plt.subplots(figsize=(style.SINGLE, 2.6), layout="constrained")
    panel_bars(ax_si, nets, "Net (CrystalNets, all-node)")
    ax_si.legend(loc="lower right", frameon=False, fontsize=7, handlelength=1.0, borderaxespad=0.1)
    style.save(fig_si, a.out, f"{a.name}_si_nets")

    lines = ["# Figure 5 numbers (public ARC-MOF map + aggregate shares)", "",
             f"- map: {n_hyp + n_exp:,} structures; hypothetical {n_hyp:,}; experimental records {n_exp:,} "
             f"({nfam:,} refcode families)",
             f"- outside the frame: {out_h} hypothetical, {out_e} experimental",
             f"- panel a: {n_up:,} structures with a simulated CO2 post-combustion working capacity; colour 0-{vmax:g} mmol/g "
             f"(99th percentile, higher values shown at the top colour)",
             *uptake_numbers(C),
             *[f"- panel d, {lab}: {n:,} structures with a largest cavity diameter; median {med:.2f} A (10th-90th percentile "
               f"{p10:.2f}-{p90:.2f})" for lab, n, med, p10, p90 in pores],
             f"- Spearman rho of largest cavity diameter with map axis 1: {C[['x', 'Di']].corr('spearman').iloc[0, 1]:+.2f}",
             f"- shares from {a.shares}"]
    (a.out / f"{a.name}_numbers.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"written {a.out}/{a.name}.pdf/.tiff/.png and {a.name}_si_nets  font {style.FONT}")


if __name__ == "__main__":
    main()
