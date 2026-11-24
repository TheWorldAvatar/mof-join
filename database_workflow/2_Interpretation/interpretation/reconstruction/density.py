"""Source geometry field definitions and dimensional density ratios."""

import math


def number(x):
    """Read a finite source number or return no numeric value."""
    try:
        n = float(x)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def positive_ratio(a, b):
    """Return a ratio only when both inputs are positive finite numbers."""
    a, b = (number(a), number(b))
    return a / b if a is not None and b is not None and (a > 0) and (b > 0) else None


CORE_MAP = {
    "LCD": ("largest_cavity_diameter", "angstrom"),
    "PLD": ("pore_limiting_diameter", "angstrom"),
    "LFPD": ("free_path_cavity_diameter", "angstrom"),
    "ASA_m2_cm3": ("accessible_surface_area_volumetric", "m2/cm3"),
    "ASA_m2_g": ("accessible_surface_area_gravimetric", "m2/g"),
    "NASA_m2_cm3": ("nonaccessible_surface_area_volumetric", "m2/cm3"),
    "NASA_m2_g": ("nonaccessible_surface_area_gravimetric", "m2/g"),
    "AV_VF": ("accessible_volume_fraction", "1"),
    "AV_cm3_g": ("accessible_pore_volume_gravimetric", "cm3/g"),
    "NAV_cm3_g": ("nonaccessible_pore_volume_gravimetric", "cm3/g"),
}
MOF_MAP = {
    "Df (Å)": ("pore_limiting_diameter", "angstrom"),
    "Di (Å)": ("largest_cavity_diameter", "angstrom"),
    "Dif (Å)": ("free_path_cavity_diameter", "angstrom"),
    "GSA (m^2/g)": ("accessible_surface_area_gravimetric", "m2/g"),
    "VSA (m^2/cm^3)": ("accessible_surface_area_volumetric", "m2/cm3"),
    "POAV (Å^3)": ("accessible_pore_volume_cell", "angstrom3"),
    "PONAV (Å^3)": ("nonaccessible_pore_volume_cell", "angstrom3"),
    "POAV_vol_frac": ("accessible_volume_fraction", "1"),
    "PONAV_vol_frac": ("nonaccessible_volume_fraction", "1"),
    "GPOAV (cm^3/g)": ("accessible_pore_volume_gravimetric", "cm3/g"),
    "GPONAV (cm^3/g)": ("nonaccessible_pore_volume_gravimetric", "cm3/g"),
    "GPOV (cm^3/g)": ("total_pore_volume_gravimetric", "cm3/g"),
    "VPOV (cm^3/cm^3)": ("total_volume_fraction", "1"),
}
