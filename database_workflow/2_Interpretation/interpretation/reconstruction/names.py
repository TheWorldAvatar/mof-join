"""Normalize display labels without merging functionalised name variants."""

import re
import unicodedata

PREFIXES = (
    "IRMOF HKUST UiO MIL ZIF ZIFL MOF PCN NU NOTT DUT CAU "
    "CPO CPL CALF DMOF UMCM UTSA MFU SNU ITQ IFP IEF FJI "
    "JUC JLU NJU ZJU ZJNU NJTU NENU NPF NTU BUT FJU SNNU "
    "LCUH HIAM USTC UHM UIO IITKGP MIP MFM CPM SUM UMC MUV "
    "CuBTC Basolite"
).split()
FAMILY = re.compile(
    "(?<![A-Za-z0-9])("
    + "|".join(sorted(set(PREFIXES), key=len, reverse=True))
    + ")[ -]?(\\d+[A-Za-z]?)(?![0-9])",
    re.I,
)


def clean(value):
    """Normalize Unicode and whitespace while preserving chemical suffixes."""
    if value is None:
        return ""
    s = unicodedata.normalize("NFKC", str(value))
    s = s.translate(
        str.maketrans({"−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-", "\xad": ""})
    )
    return re.sub("\\s+", " ", s).strip().strip('"')


def normalize(value):
    """Normalize name spelling without asserting chemical identity."""
    s = clean(value).casefold()
    s = re.sub("\\s*-\\s*", "-", s)
    s = FAMILY.sub(lambda m: m[1].casefold() + "-" + m[2].casefold(), s)
    return s
