"""Quick check that the CSD Python API works (run with the CCDC python.exe).

Prints the API and database versions, the number of entries, and for one
public structure (HKUST-1, FIQCEN) whether it has 3D coordinates and its pore
sizes from the CSD pore analyser. No other data is printed.
"""
import time
t0 = time.time()
import ccdc
from ccdc import io
print("ccdc API", ccdc.__version__)
reader = io.EntryReader("CSD")
print("database", getattr(reader, "version", "?"), "entries", len(reader))
entry = reader.entry("FIQCEN")
crystal = entry.crystal
print("FIQCEN 3D coordinates:", entry.has_3d_structure, "disordered:", entry.has_disorder)
try:
    from ccdc.descriptors import CrystalDescriptors
    pa = CrystalDescriptors.PoreAnalyser(crystal)
    print(f"pore analyser: PLD {pa.pore_limiting_diameter:.2f} A, max pore {pa.max_pore_diameter:.2f} A")
except Exception as exc:
    print("pore analyser not available:", type(exc).__name__, exc)
print(f"done in {time.time() - t0:.0f} s")
