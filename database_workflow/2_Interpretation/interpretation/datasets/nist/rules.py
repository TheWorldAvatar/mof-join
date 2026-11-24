"""Interpret NIST curve–adsorbent–publication links and measurement context."""

from interpretation.claims import label, mark, relation
from interpretation.common import quantity

VERSION = "5"
PRESSURES = {
    "Pa": 1,
    "kPa": 1000,
    "MPa": 1000000,
    "bar": 100000,
    "atm": 101325,
    "torr": 101325 / 760,
    "mmHg": 101325 / 760,
}
UPTAKES = {"mmol/g": 1, "mol/kg": 1, "mol/g": 1000}


def interpret_fields(output, fields, table):
    """Keep measurements on their reported adsorbent; a reference is not a sample."""
    if "isotherm_data" not in fields:
        return
    output["record_type"] = "adsorption_curve"
    adsorbent = fields.get("adsorbent") or {}
    if isinstance(adsorbent, dict) and adsorbent.get("hashkey"):
        relation(
            output,
            "measured_for_adsorbent",
            dict(dataset="nist", scheme="nist_adsorbent", value=adsorbent["hashkey"]),
            "adsorbent",
            adsorbent,
            sample_identity="unresolved",
        )
    if fields.get("DOI"):
        relation(
            output,
            "reported_in_publication",
            dict(scheme="doi", value=fields["DOI"]),
            "DOI",
            fields["DOI"],
            article_source=fields.get("articleSource"),
        )
    context = {
        key: fields.get(key)
        for key in (
            "filename",
            "DOI",
            "articleSource",
            "category",
            "adsorbates",
            "isotherm_type",
            "compositionType",
            "adsorptionUnits",
            "pressureUnits",
            "temperature",
        )
    }
    context.update(
        subject="adsorbent_observation",
        adsorbent=adsorbent,
        sample_identity="unresolved",
        basis=fields.get("isotherm_type") or "unspecified",
    )
    for key in (
        "category",
        "adsorbates",
        "articleSource",
        "isotherm_type",
        "compositionType",
    ):
        label(output, fields, key, key, "provider_curve_metadata")
    rows = fields.get("isotherm_data")
    if not isinstance(rows, list):
        output["issues"].append("invalid_isotherm_data")
        return
    mark(output, fields, "isotherm_data")
    output["recognized_fields"].remove("isotherm_data")
    output["partially_interpreted_fields"].append("isotherm_data")
    for i, point in enumerate(rows):
        if not isinstance(point, dict):
            output["issues"].append("invalid_isotherm_point")
            continue
        pressure = quantity(
            "pressure",
            point.get("pressure"),
            fields.get("pressureUnits"),
            "Pa",
            (PRESSURES[fields["pressureUnits"]], 0)
            if fields.get("pressureUnits") in PRESSURES
            else None,
            f"isotherm_data.{i}.pressure",
            context,
        )
        point_context = dict(
            context,
            point_index=i,
            pressure_Pa=pressure["value"],
            raw_pressure=point.get("pressure"),
            pressure_status=pressure["status"],
        )
        species = point.get("species_data") or []
        if not isinstance(species, list):
            output["issues"].append("invalid_species_data")
            continue
        for j, item in enumerate(species):
            if not isinstance(item, dict):
                continue
            factor = UPTAKES.get(fields.get("adsorptionUnits"))
            obs = quantity(
                "adsorption_uptake",
                item.get("adsorption"),
                fields.get("adsorptionUnits"),
                "mmol/g",
                (factor, 0) if factor is not None else None,
                f"isotherm_data.{i}.species_data.{j}.adsorption",
                dict(
                    point_context,
                    gas_inchikey=item.get("InChIKey"),
                    composition=item.get("composition"),
                ),
            )
            output["observations"].append(obs)
        if point.get("total_adsorption") is not None:
            factor = UPTAKES.get(fields.get("adsorptionUnits"))
            output["observations"].append(
                quantity(
                    "total_adsorption_uptake",
                    point["total_adsorption"],
                    fields.get("adsorptionUnits"),
                    "mmol/g",
                    (factor, 0) if factor is not None else None,
                    f"isotherm_data.{i}.total_adsorption",
                    point_context,
                )
            )
    return
