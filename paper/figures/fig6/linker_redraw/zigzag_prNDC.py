"""Redraw of the hMOF 1002240 linker picture (3-propyl-2,6-NDC) with the propyl chain as a zigzag (C-C-C 120 deg in plane,
1.50 A bonds) instead of RDKit's straight line. Reads figures/fig6/linker_DB5_..._12.xyz (not changed), writes here."""
import os, shutil, sys, subprocess, numpy as np
from pathlib import Path
H = Path(__file__).resolve().parent; L = next(p for p in H.parents if (p / "figures/fig6").is_dir())   # the paper folder
src = L / "figures/fig6/linker_DB5_hypotheticalMOF_1002240_0_0_3_13_9_12.xyz"
sign = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
ln = src.read_text().splitlines(); n = int(ln[0]); A = [l.split() for l in ln[2:2 + n]]
el = [a[0] for a in A]; X = np.array([[float(v) for v in a[1:]] for a in A])
c1, c2, c3, c4 = 0, 1, 2, 3                      # CH3, CH2, CH2, ring carbon (checked: collinear in the source)
def rot(v, t): t = np.radians(t); return np.array([v[0]*np.cos(t) - v[1]*np.sin(t), v[0]*np.sin(t) + v[1]*np.cos(t), 0])
u = (X[c3] - X[c4]); u /= np.linalg.norm(u)
B = 1.50 * 1.40 / 1.50 * 1.50 / 1.40             # 1.50 A sp3 C-C
new = {c3: X[c4] + rot(u, sign * 30) * 1.50}
new[c2] = new[c3] + rot(u, -sign * 30) * 1.50
new[c1] = new[c2] + rot(u, sign * 30) * 1.50
# chain hydrogens: 1.0 A, out of plane (hidden in the drawing, kept so the bond orders stay single)
Hs = {c1: [19, 20, 21], c2: [22, 23], c3: [24, 25]}
for c, hs in Hs.items():
    nb = [new[k] for k in (c - 1, c + 1) if k in new] + ([X[c4]] if c == c3 else [])
    out = new[c] - np.mean(nb, 0); out = out / np.linalg.norm(out) if np.linalg.norm(out) > 1e-6 else np.zeros(3)
    dirs = [out * 0.33 + np.array([0, 0, 0.94]), out * 0.33 - np.array([0, 0, 0.94])] if len(hs) == 2 else \
           [out, out * -0.33 + np.array([0, 0, 0.94]) + 0.0, out * -0.33 - np.array([0, 0, 0.94])]
    if len(hs) == 3:
        p = np.array([-out[1], out[0], 0]); dirs = [out * 0.33 + 0.94 * (np.cos(f) * p + np.sin(f) * np.array([0, 0, 1])) for f in np.radians([0, 120, 240])]
    for h, d in zip(hs, dirs): X[h] = new[c] + d / np.linalg.norm(d) * 1.0
for c, p in new.items(): X[c] = p
for h in [i for i in range(n) if el[i] == "H" and i not in sum(Hs.values(), [])]:
    pass
assert all(el[h] == "H" for h in sum(Hs.values(), [])) and all(el[c] == "C" for c in (c1, c2, c3, c4))
XYZRENDER = os.environ.get("XYZRENDER") or shutil.which("xyzrender") or sys.exit("xyzrender not found: pip install xyzrender, or set XYZRENDER")
nm = H / f"linker_prNDC_zigzag{'' if sign > 0 else '_flip'}"
nm.with_suffix(".xyz").write_text(f"{n}\nprNDC zigzag\n" + "".join(f"{e} {x:.4f} {y:.4f} {z:.4f}\n" for e, (x, y, z) in zip(el, X)))
for ext in ("png", "svg"):
    r = subprocess.run([XYZRENDER, str(nm.with_suffix(".xyz")), "-S", "1200", "-o", str(nm.with_suffix("." + ext))], capture_output=True, text=True)
    print(ext, r.returncode, r.stderr[-300:])
d = lambda i, j: np.linalg.norm(X[i] - X[j])
ang = lambda i, j, k: np.degrees(np.arccos(np.dot(X[i]-X[j], X[k]-X[j]) / d(i, j) / d(k, j)))
print("C-C", round(d(c4, c3), 2), round(d(c3, c2), 2), round(d(c2, c1), 2), "angles", round(ang(c4, c3, c2)), round(ang(c3, c2, c1)))
print("min distance chain C to other heavy atoms", round(min(d(c, j) for c in (c1, c2) for j in range(n) if el[j] != "H" and j not in (c1, c2, c3)), 2))
