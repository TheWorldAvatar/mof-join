"""Kernel PCovR map of all ARC-MOF structures with RACs and Zeo++ pore geometry, with the experimental frameworks placed on it.
Same recipe as kernel_test.py (block-scaled RACs + geometry; Gaussian kernel, gamma = 0.25 x median heuristic; PCovR mixing 0.5 on the
four simulated properties), scaled up: 5,000 farthest-point-sampled landmarks as Nystroem centres, fit on a sample of training families,
every structure projected. Experimental = ARC-MOF DB12 (CoRE MOF 2019 refcodes) and DB14 (lower-case refcodes, P1 variants).
Check on held-out building-block families: uptake from 10 map neighbours (R2), trustworthiness, arch, axis correlations with geometry."""
import argparse, re, time, numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler, SplineTransformer
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LinearRegression, RidgeCV
from sklearn.neighbors import KNeighborsRegressor
from sklearn.kernel_approximation import Nystroem
from sklearn.manifold import trustworthiness
from skmatter.decomposition import PCovR
ap = argparse.ArgumentParser(); ap.add_argument("--data", default="data/full"); ap.add_argument("--out", default="results/full_kernel_map")
ap.add_argument("--landmarks", type=int, default=5000); ap.add_argument("--fit", type=int, default=60000); ap.add_argument("--gamma-factor", type=float, default=0.25); ap.add_argument("--centres", choices=["fps", "random"], default="fps")
a = ap.parse_args(); import os; os.makedirs(a.out, exist_ok=True)
t0 = time.time(); log = lambda s: print(f"[{time.time() - t0:6.0f} s] {s}", flush=True); rng = np.random.default_rng(0)
names = np.array([l.strip() for l in open(f"{a.data}/racs_names.txt")]); cols = [l.strip() for l in open(f"{a.data}/racs_columns.txt")]
keep = [i for i, c in enumerate(cols) if re.match(r"^(f|mc|D_mc|lc|D_lc|func|D_func)-", c)]
Xr = np.nan_to_num(np.load(f"{a.data}/racs.npy", mmap_mode="r")[:, keep].astype(np.float32)); Xr = Xr[:, Xr.std(0) > 0]
gcols = ["Density", "gASA", "vASA", "AVAf", "POAVAf", "Di", "Df", "Dif"]
G = pd.read_csv(f"{a.data}/geometry.csv.gz", low_memory=False).drop_duplicates("entry").set_index("entry")
Xg = G.reindex(names)[gcols].to_numpy(np.float32); ok = np.isfinite(Xg).all(1)
names, Xr, Xg = names[ok], Xr[ok], Xg[ok]; n = len(names)
db = np.array([e.split("-", 1)[0] for e in names]); exp = np.isin(db, ["DB12", "DB14"])
refam = np.array([e.split("-", 1)[1][:6].upper() if x else "" for e, x in zip(names, exp)])
log(f"{n:,} structures with RACs + geometry ({(~ok).sum():,} without geometry dropped); experimental {exp.sum():,} records, {len(set(refam[exp])):,} refcode families")
bl = lambda X: (StandardScaler().fit_transform(X) / np.sqrt(X.shape[1])).astype(np.float32)
X = np.hstack([bl(Xr), bl(Xg)]); del Xr
P = pd.read_csv(f"{a.data}/process.csv.gz")
targets = [("post-combustion-vsa", "mmol/g_working_capacity", "CO2 post-comb"), ("post-combustion-vsa", "selectivity", "CO2/N2 sel (log)"),
           ("pre-combustion-40-40", "mmol/g_working_capacity", "CO2 pre-comb"), ("methane-storage-psa", "mmol/g_working_capacity", "CH4 storage")]
Yt = np.column_stack([pd.Series(names).map(P[P.process == p].set_index("entry")[c]).to_numpy(float) for p, c, _ in targets]); Yt[:, 1] = np.log10(np.where(Yt[:, 1] > 0, Yt[:, 1], np.nan))
hasy = np.isfinite(Yt).all(1)
fam = np.array([re.sub(r"_[a-z0-9]+$", "", re.sub(r"\.sym\.\d+$", "", e)) if e.startswith("DB0-") else re.sub(r"\.sym\.\d+$", "", e) for e in names])
fam = np.where(exp, refam, fam); u = np.unique(fam); tf = set(u[rng.random(len(u)) < 0.2]); te = np.array([f in tf for f in fam]); tr = ~te
log(f"with all four simulated properties {hasy.sum():,}; train {(hasy & tr).sum():,}, held out {(hasy & te).sum():,} (by family)")
# farthest-point sampling of landmarks over all structures (no properties used)
if a.centres == "fps":
    sq = (X * X).sum(1); L = [int(rng.integers(n))]; d = np.full(n, np.inf, np.float32)
    for i in range(a.landmarks - 1):
        d = np.minimum(d, np.maximum(sq + sq[L[-1]] - 2 * X @ X[L[-1]], 0)); L.append(int(d.argmax()))
    L = np.array(L)
else: L = rng.choice(n, a.landmarks, replace=False)
log(f"{a.centres}: {len(L)} landmarks ({exp[L].sum()} experimental)")
s = X[rng.choice(n, 3000, replace=False)].astype(np.float64); g0 = 1 / np.median(((s[:1500, None] - s[None, 1500:]) ** 2).sum(-1))
ny = Nystroem(kernel="rbf", gamma=g0 * a.gamma_factor, n_components=len(L)).fit(X[L].astype(np.float64))
fit = rng.choice(np.flatnonzero(hasy & tr), min(a.fit, (hasy & tr).sum()), replace=False)
Kf = ny.transform(X[fit].astype(np.float64)); mu = Kf.mean(0); ys = StandardScaler().fit(Yt[fit])
m = PCovR(mixing=0.5, n_components=2, regressor=RidgeCV(alphas=np.logspace(-4, 2, 13))).fit(Kf - mu, ys.transform(Yt[fit])); del Kf
log(f"PCovR fitted on {len(fit):,} training structures")
Z = np.vstack([m.transform(ny.transform(X[i:i + 20000].astype(np.float64)) - mu) for i in range(0, n, 20000)]); log("all structures projected")
if np.corrcoef(Z[:, 0], Xg[:, 1])[0, 1] < 0: Z[:, 0] *= -1  # axis 1 points towards larger pores (gASA)
pd.DataFrame({"entry": names, "db": db, "experimental": exp, "x": Z[:, 0], "y": Z[:, 1], "held_out": te}).to_csv(f"{a.out}/coords.csv.gz", index=False)
# checks on held-out families
itr, ite = np.flatnonzero(hasy & tr), np.flatnonzero(hasy & te); ite_s = rng.choice(ite, min(50000, len(ite)), replace=False)
yz = ys.transform(Yt); pred = KNeighborsRegressor(n_neighbors=10, weights="distance").fit(Z[itr], yz[itr]).predict(Z[ite_s])
r2 = 1 - ((yz[ite_s] - pred) ** 2).sum(0) / ((yz[ite_s] - yz[ite_s].mean(0)) ** 2).sum(0)
sub = rng.choice(ite, 4000, replace=False); tw = trustworthiness(X[sub], Z[sub], n_neighbors=10)
arch = make_pipeline(SplineTransformer(n_knots=8, degree=3), LinearRegression()).fit(Z[:, [0]], Z[:, 1]).score(Z[:, [0]], Z[:, 1])
corr = {k: [np.corrcoef(Z[:, k], Xg[:, j])[0, 1] for j in range(len(gcols))] for k in range(2)}
inside = lambda q: np.mean((Z[exp] >= np.percentile(Z[~exp], 100 - q, 0)) .all(1) & (Z[exp] <= np.percentile(Z[~exp], q, 0)).all(1))
nn = KNeighborsRegressor(n_neighbors=1).fit(Z[~exp], np.zeros((~exp).sum())); dist_exp = nn.kneighbors(Z[exp])[0][:, 0]
sh = rng.choice(np.flatnonzero(~exp), exp.sum(), replace=False); dist_hyp = KNeighborsRegressor(n_neighbors=2).fit(Z[~exp], np.zeros((~exp).sum())).kneighbors(Z[sh])[0][:, 1]
md = [__doc__, "", f"{n:,} structures; experimental {exp.sum():,} records ({len(set(refam[exp])):,} refcode families); {a.centres} landmarks {len(L):,}; PCovR fitted on {len(fit):,}.",
      "", "| check on held-out families | value |", "|---|---|"]
md += [f"| uptake R2 from 10 map neighbours, {t[2]} | {r:.2f} |" for t, r in zip(targets, r2)]
md += [f"| mean uptake R2 | {r2.mean():.3f} |", f"| trustworthiness (10 neighbours, 4,000 structures) | {tw:.3f} |", f"| arch (0 = none) | {arch:.2f} |"]
md += [f"| axis {k+1} vs geometry | " + ", ".join(f"{g} {c:+.2f}" for g, c in zip(gcols, corr[k])) + " |" for k in range(2)]
md += [f"| experimental inside the hypothetical 1-99% box | {inside(99):.1%} |",
       f"| median map distance, experimental to nearest hypothetical / hypothetical to nearest other hypothetical | {np.median(dist_exp):.4f} / {np.median(dist_hyp):.4f} |"]
open(f"{a.out}/full_kernel_map.md", "w").write("\n".join(md)); print("\n".join(md))
# figure: (a) hypothetical density + experimental frameworks, (b) simulated post-combustion CO2
ink, surf, grid, accent = "#0b0b0b", "#fcfcfb", "#e3e2dd", "#d1495b"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7})
fig, axs = plt.subplots(1, 2, figsize=(17.1 / 2.54, 7.6 / 2.54), facecolor=surf, layout="constrained")
lo, hi = np.percentile(Z, 0.2, 0), np.percentile(Z, 99.8, 0); pad = 0.04 * (hi - lo); ext = (lo[0] - pad[0], hi[0] + pad[0], lo[1] - pad[1], hi[1] + pad[1])
ax = axs[0]; ax.hexbin(Z[~exp, 0], Z[~exp, 1], gridsize=120, extent=ext, bins="log", cmap="Greys", mincnt=1, lw=0, rasterized=True)
ax.scatter(Z[exp, 0], Z[exp, 1], s=0.6, c=accent, lw=0, rasterized=True, label=f"experimental ({len(set(refam[exp])):,} refcode families)")
ax.legend(loc="lower left", fontsize=6, frameon=False, markerscale=6); ax.set_title(f"(a) {(~exp).sum():,} hypothetical (grey density) and experimental frameworks", loc="left", fontsize=6.5)
ax = axs[1]; v = Yt[hasy, 0]; o = np.argsort(v); vmin, vmax = np.percentile(v, [1, 99])
sc = ax.scatter(Z[hasy][o, 0], Z[hasy][o, 1], s=0.15, c=v[o], cmap="viridis", vmin=vmin, vmax=vmax, lw=0, rasterized=True)
fig.colorbar(sc, ax=ax, shrink=0.85, pad=0.01).set_label("mmol/g", fontsize=6); ax.set_title(f"(b) simulated CO$_2$ working capacity, post-combustion ({hasy.sum():,})", loc="left", fontsize=6.5)
for ax in axs:
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([]); ax.set_facecolor(surf)
    ax.set_xlabel("map axis 1 (larger pores →)"); ax.set_ylabel("map axis 2")
    for s_ in ax.spines.values(): s_.set_color(grid)
fig.savefig(f"{a.out}/full_kernel_map.png", dpi=300, facecolor=surf); log("figure written")
