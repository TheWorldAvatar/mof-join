"""Check our NIST table against NIST's own database (ISODB, adsorption.nist.gov) through its public API.

Run from the top folder (needs internet):
    ~/.venvs/mof/bin/python nist/fetch_nist_isodb.py                    # isotherm list + material list (2 downloads)
    ~/.venvs/mof/bin/python nist/fetch_nist_isodb.py --material-details # also one request per adsorbent (synonyms; ~10 min)

Needs results/nist/nist_isotherms.csv (run nist/nist_isotherms.py first). Downloads are cached in
results/nist/isodb/ and reused; delete that folder to download again.

Answers, in results/nist/isodb_check.md:
  1. Are all our 2,768 isotherm ids in ISODB, and do NIST's adsorbent, gas, temperature and category agree?
  2. Is our CO2-only table a subset: how many isotherms does ISODB hold for the same adsorbents, by gas?
  3. NIST's own adsorbent id (hashkey) per material name: do several of our names share one NIST adsorbent,
     or one name cover several adsorbents? With --material-details: NIST's synonyms per adsorbent, which
     the material-link script can use as extra names (written to results/nist/isodb_materials.csv).
The API's field names are not documented in detail; the script prints the keys of the first record of each
download so a mismatch is easy to spot.
"""
import argparse, json, time, urllib.request
from collections import Counter
from pathlib import Path

import pandas as pd

STACK = Path(__file__).resolve().parents[1]
API = "https://adsorption.nist.gov/isodb/api"
# NIST refuses Python's default client name (403 Forbidden); identify as a normal browser
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"


def get(url, cache, retries=3):
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read().decode("utf-8"))
            cache.write_text(json.dumps(data), encoding="utf-8")
            return data
        except Exception as e:   # network hiccup: wait and retry
            print(f"  {url}: {e} (try {i + 1}/{retries})")
            time.sleep(2 ** (i + 1))
    raise SystemExit(f"could not download {url}")


def pick(d, *keys):
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return None


GASES = {"CURLTUGMZLYLDI-UHFFFAOYSA-N": "CO2", "IJGRMHOSHXDMSA-UHFFFAOYSA-N": "N2", "VNWKTOKETHGBQD-UHFFFAOYSA-N": "CH4",
         "UFHFLCQGNIYNRP-UHFFFAOYSA-N": "H2", "XKRFYHLGVUSROY-UHFFFAOYSA-N": "Ar", "MYMOFIZGZYHOMD-UHFFFAOYSA-N": "O2",
         "XLYOFNOQVPJJNP-UHFFFAOYSA-N": "H2O", "UGFAIRIUMAVXCW-UHFFFAOYSA-N": "CO", "SWQJXJOGLNCZEY-UHFFFAOYSA-N": "He",
         "OTMSDBZUPAUEDD-UHFFFAOYSA-N": "C2H6", "VGGSQFUCUMXWEO-UHFFFAOYSA-N": "C2H4", "ATUOYWHBWRKTHZ-UHFFFAOYSA-N": "C3H8",
         "QQONPFPTGQHPMA-UHFFFAOYSA-N": "C3H6", "HSFWRNGVRCDJHI-UHFFFAOYSA-N": "C2H2", "FHHJDRFHHWUPDG-UHFFFAOYSA-N": "Kr",
         "FHNFHKCVQCLJFQ-UHFFFAOYSA-N": "Xe", "RAHZWNYVWXNFOC-UHFFFAOYSA-N": "SO2", "QGZKDVFQNNGYKY-UHFFFAOYSA-N": "NH3",
         "RWSOTUBLDIXVET-UHFFFAOYSA-N": "H2S", "MWUXSHHQAYIFBG-UHFFFAOYSA-N": "NO", "JCXJVPUVTGWSNB-UHFFFAOYSA-N": "NO2"}


def flat_isotherm(r):
    ads = pick(r, "adsorbent") or {}
    gases = pick(r, "adsorbates") or []
    return dict(isotherm_id=pick(r, "filename", "Filename", "id"),
                nist_adsorbent_hashkey=pick(ads, "hashkey", "hashKey"), nist_adsorbent_name=pick(ads, "name"),
                nist_gases="; ".join(sorted(GASES.get(pick(g, "InChIKey"), str(pick(g, "name", "InChIKey"))) for g in gases)),
                nist_n_gases=len(gases), nist_temperature=pick(r, "temperature"),
                nist_category=pick(r, "category"), nist_doi=pick(r, "DOI", "doi"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--material-details", action="store_true")
    ap.add_argument("--out", type=Path, default=STACK / "results" / "nist")
    a = ap.parse_args()
    cache = a.out / "isodb"
    cache.mkdir(parents=True, exist_ok=True)
    ours = pd.read_csv(a.out / "nist_isotherms.csv")

    iso_list = get(f"{API}/isotherms.json", cache / "isotherms.json")
    mats = get(f"{API}/materials.json", cache / "materials.json")
    print("isotherms.json:", len(iso_list), "records; keys of first:", list(iso_list[0])[:15])
    print("materials.json:", len(mats), "records; keys of first:", list(mats[0])[:15])
    nist = pd.DataFrame([flat_isotherm(r) for r in iso_list])
    names = {pick(x, "hashkey"): pick(x, "name") for x in mats}       # the isotherm list gives only the hashkey
    nist["nist_adsorbent_name"] = nist.nist_adsorbent_name.fillna(nist.nist_adsorbent_hashkey.map(names))
    nist["key"] = nist.isotherm_id.astype(str).str.lower()
    ours["key"] = ours.isotherm_id.astype(str).str.lower()
    m = ours.merge(nist, on="key", how="left", suffixes=("", "_nist"))
    found = m.nist_adsorbent_hashkey.notna() | m.nist_category.notna()
    L = ["# Our NIST table vs NIST ISODB", "",
         f"- ISODB isotherms (all gases): {len(nist):,}; adsorbents listed: {len(mats):,}",
         f"- Our isotherms found in ISODB by id: {int(found.sum()):,} of {len(ours):,}"]
    mf = m[found]
    if len(mf):
        tdiff = (pd.to_numeric(mf.nist_temperature, errors="coerce") - mf.temperature_K).abs() > 0.5
        L += [f"- Temperature differs: {int(tdiff.sum())}; more than one gas (mixture): {int((mf.nist_n_gases > 1).sum())}",
              f"- Category: {dict(Counter(mf.nist_category.astype(str)))}",
              f"- Our material name differs from NIST's adsorbent name: {int((mf.material != mf.nist_adsorbent_name).sum())}",
              f"- Our paper DOI (rebuilt from the file name) differs from NIST's DOI field: "
              f"{int((mf.paper_doi.str.lower() != mf.nist_doi.astype(str).str.lower().str.strip()).sum())}"]
        per_name = mf.groupby("material").nist_adsorbent_hashkey.nunique()
        per_key = mf.groupby("nist_adsorbent_hashkey").material.nunique()
        L += [f"- Our {mf.material.nunique()} names map to {mf.nist_adsorbent_hashkey.nunique()} NIST adsorbents; "
              f"names covering >1 adsorbent: {int((per_name > 1).sum())}; adsorbents under >1 of our names: {int((per_key > 1).sum())}"]
        keys = set(mf.nist_adsorbent_hashkey.dropna())
        same = nist[nist.nist_adsorbent_hashkey.isin(keys)]
        L += ["", f"## Everything ISODB holds for the same adsorbents: {len(same):,} isotherms (we have {len(ours):,})", "",
              "| gas(es) | isotherms |", "|---|---:|"]
        for g, n in same.nist_gases.value_counts().head(15).items():
            L.append(f"| {g} | {n:,} |")
        m.drop(columns=["key"]).to_csv(a.out / "isodb_isotherm_check.csv", index=False)
        if a.material_details:
            rows = []
            for i, k in enumerate(sorted(keys)):
                d = get(f"{API}/material/{k}.json", cache / f"material_{k}.json")
                syn = pick(d, "synonyms", "Synonyms") or []
                rows.append(dict(nist_adsorbent_hashkey=k, nist_name=pick(d, "name"),
                                 synonyms="; ".join(map(str, syn)),
                                 external="; ".join(map(str, pick(d, "External_Resources", "external_resources") or []))))
                if i % 50 == 0:
                    print(f"  material details {i}/{len(keys)}")
                time.sleep(0.5)
            md = pd.DataFrame(rows)
            md.to_csv(a.out / "isodb_materials.csv", index=False)
            L += ["", f"- Adsorbents with NIST synonyms: {int(md.synonyms.ne('').sum())} of {len(md)}"]
    (a.out / "isodb_check.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
