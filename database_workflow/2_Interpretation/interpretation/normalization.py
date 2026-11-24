"""Normalize reported identifiers and values without assigning a structure."""

import hashlib
import json
import math
import re

METALS = set(
    "Li Be Na Mg Al K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Rb Sr Y Zr Nb Mo Tc "
    "Ru Rh Pd Ag Cd In Sn Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu "
    "Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Th Pa U Np Pu".split()
)
METAL_WORDS = dict(
    zinc="Zn",
    copper="Cu",
    cobalt="Co",
    nickel="Ni",
    cadmium="Cd",
    manganese="Mn",
    iron="Fe",
    silver="Ag",
    lead="Pb",
    zirconium="Zr",
    aluminum="Al",
    aluminium="Al",
    magnesium="Mg",
    calcium="Ca",
    chromium="Cr",
    titanium="Ti",
    indium="In",
    hafnium="Hf",
)
ALIASES = {
    "cubtc": "hkust-1",
    "cu-btc": "hkust-1",
    "cu3(btc)2": "hkust-1",
    "irmof-1": "mof-5",
    "uio-66(zr)": "uio-66",
    "zif-8(zn)": "zif-8",
}


def compact(value):
    """Serialize a value consistently for provenance and exact deduplication."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    """Identify exact reported content, without discarding provenance fields."""
    return hashlib.sha256(compact(value).encode()).hexdigest()


def reported_number(value):
    """Accept finite numerical values; missing and malformed values stay null."""
    try:
        result = float(value)
    except (ValueError, TypeError):
        return None
    return result if math.isfinite(result) else None


def doi(value):
    """Normalize a DOI spelling without guessing or correcting its identity."""
    text = (
        re.sub(
            r"^https?://(?:dx\.)?doi.org/|^doi:\s*", "", str(value).strip(), flags=re.I
        )
        .lower()
        .rstrip(".,; ")
    )
    return text if re.match(r"^10\.\d{4,9}/\S+", text) else None


def name(value):
    """Normalize a whole name; keep functionalisation and metal qualifiers."""
    text = re.sub(r"\s+", "", str(value or "").lower().strip())
    for dash in "–—‐":
        text = text.replace(dash, "-")
    return ALIASES.get(text, text)


def usable_name(value):
    """Reject generic and paper-local labels as global material identifiers."""
    text = name(value)
    if text == "mof-5":
        return True
    return bool(
        4 <= len(text) <= 60
        and re.search(r"[a-z]", text)
        and not re.match(r"^(?:catena|compound|complex|references)", text)
        and not re.fullmatch(r"(?:[a-z]{1,2}-?)?(?:mof|mofs|cp)|mof-?[0-9][a-z]?", text)
        and not re.fullmatch(r"\d{2}-[a-z]{3}", text)
    )


def metals(value):
    """Read element symbols and explicit common metal names, without inference."""
    text = str(value or "")
    result = set(re.findall(r"[A-Z][a-z]?", text)) & METALS
    result.update(
        v for k, v in METAL_WORDS.items() if re.search(r"\b" + k + r"\b", text, re.I)
    )
    return sorted(result)


def refcode(value):
    """Extract a complete refcode only from a source structure-key prefix."""
    match = re.match(r"^([A-Z]{6}(?:\d{2})?)(?:_|$)", str(value or ""))
    return match.group(1) if match else None
