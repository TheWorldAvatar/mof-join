"""Interpret CoRE 2025 source mappings, pore fields and method-specific labels."""

from interpretation.claims import close, identifiers, label, scalar
from interpretation.common import lookup, number
from interpretation.datasets.core import enrich_links, interpret_metadata

VERSION = "5"
DIAMETER_EVIDENCE = {
    "provider_code_commit": "64ecfc616ada9b76371b4424be84757b9638dae9",
    "README_definitions_reversed": True,
    "values_swapped": False,
    "verification": "provider code, ordering audit and stratified Zeo++ reproduction",
}


def area_mapping(area, g, v, volume, rho, coordinate_rho):
    """Check both unit assignments against independently calculated cell properties."""
    values = [number(x) for x in (area, g, v, volume, rho, coordinate_rho)]
    area, g, v, volume, rho, coordinate_rho = values
    if area == g == v == 0:
        return "zero_invariant"
    if any(x is None or x <= 0 for x in values) or not close(rho, coordinate_rho):
        return "unresolved"
    expected_v = area * 10000 / volume
    declared = close(v, expected_v) and close(g, expected_v / rho)
    reversed_ = close(g, expected_v) and close(v, expected_v / rho)
    if declared:
        return (
            "both_consistent_declared_retained" if reversed_ else "declared_consistent"
        )
    return "reversed_consistent" if reversed_ else "unresolved"


def resolve_surface_areas(fields, geometry):
    """Return assignments using externally verified geometry, without mutating data.

    Geometry must contain volume_a3 and density_g_cm3 calculated from the linked
    structure. The analysis layer supplies it; raw source fields cannot substitute.
    """
    decisions = []
    for area, g, v in (("ASA", "GSA", "VSA"), ("NASA", "NGSA", "NVSA")):
        decision = area_mapping(
            *(lookup(fields, "Zeopp." + key) for key in (area, g, v)),
            geometry.get("volume_a3"),
            lookup(fields, "Zeopp.density"),
            geometry.get("density_g_cm3"),
        )
        decisions.append(
            dict(
                area=area,
                gravimetric_field=v if decision == "reversed_consistent" else g,
                volumetric_field=g if decision == "reversed_consistent" else v,
                decision=decision,
            )
        )
    return decisions


def interpret_fields(output, fields, table):
    """Expose declared meanings and defer only checks requiring independent geometry."""
    interpret_metadata(output, fields, table)
    identifiers(
        output,
        fields,
        {
            "id.common_name": "material_name",
            "reference.DOI": "doi",
            "id.mofid-v1": "mofid",
            "id.mofid-v2": "mofid",
        },
    )
    if table["locator"].endswith("CR_meta_data_SI.json") and table.get(
        "record_locator"
    ):
        identifiers(
            output,
            {"@record_key": table["record_locator"]},
            {"@record_key": "source_name"},
        )
    for key in (
        "reference.source",
        "structure_info.extension",
        "structure_info.charge",
        "structure_info.unmodified",
    ):
        label(output, fields, key, key)
    nested = isinstance(fields.get("Zeopp"), dict)
    keys = {x: "Zeopp." + x if nested else x + " (Å)" for x in ("LCD", "PLD", "LFPD")}
    lcd, pld, lfpd = (number(lookup(fields, keys[x])) for x in ("LCD", "PLD", "LFPD"))
    ordered = (
        None not in (lcd, pld, lfpd)
        and pld >= 0
        and lcd >= pld - 0.001005
        and pld - 0.001005 <= lfpd <= lcd + 0.001005
    )
    for code, prop in (
        ("LCD", "largest_cavity_diameter"),
        ("PLD", "pore_limiting_diameter"),
        ("LFPD", "free_path_cavity_diameter"),
    ):
        obs = scalar(
            output,
            fields,
            keys[code],
            prop,
            "angstrom",
            dict(method="provider_Zeo++", **DIAMETER_EVIDENCE),
        )
        if obs and not ordered:
            obs.update(value=None, status="diameter_order_unresolved")
    scalar(
        output,
        fields,
        "Zeopp.density" if nested else "Density (g/cm3)",
        "crystal_density",
        "g/cm^3",
        nonnegative=True,
    )
    for kind, prefix in (("accessible", ""), ("nonaccessible", "N")):
        for code, unit, dimension in (
            (prefix + "GSA", "m^2/g", "gravimetric"),
            (prefix + "VSA", "m^2/cm^3", "volumetric"),
        ):
            field = (
                "Zeopp." + code
                if nested
                else prefix + "ASA (" + unit.replace("^", "") + ")"
            )
            obs = scalar(
                output,
                fields,
                field,
                kind + "_surface_area_" + dimension,
                unit,
                {"method": "provider_Zeo++", "declared_unit": unit},
                nonnegative=True,
            )
            if nested and obs:
                zero_pair = all(
                    number(lookup(fields, "Zeopp." + key)) == 0
                    for key in (prefix + "ASA", prefix + "GSA", prefix + "VSA")
                )
                if zero_pair:
                    obs["context"]["area_mapping"] = "zero_invariant"
                    continue
                obs.update(
                    value=None,
                    status="requires_coordinate_area_check",
                    required_check="core2025.resolve_surface_areas",
                )
    for key in (
        "topology(SingleNodes)",
        "topology(AllNodes)",
        "topology(SingleNodes)-zeo",
        "topology(AllNodes)-zeo",
        "CrystalNets.single_nodes",
        "CrystalNets.all_nodes",
    ):
        label(
            output,
            fields,
            key,
            "topology",
            "CoRE2025:" + key,
            failed_labels_are_not_topologies=True,
        )
    return


def enrich(output, fields, table):
    """Propose the provider CSD reference for a prepared structure."""
    enrich_links(output, fields, table, "core2025")


def resolve_geometry(row, geometry):
    """Resolve only supported checks; retain the original field and failed status."""
    from copy import deepcopy

    from interpretation.common import decode, lookup, number

    observations = deepcopy(row.get("observations", []))
    if not geometry or geometry.get("quality") != "ordered_as_provided":
        return observations
    raw = row.get("raw_source")
    if not raw:
        return observations
    fields, _, _ = decode(raw["payload"], raw["headers"])
    if row["dataset"] == "core2025":
        decisions = resolve_surface_areas(
            fields,
            dict(volume_a3=geometry["volume"], density_g_cm3=geometry["density"]),
        )
        for obs in observations:
            if obs.get("required_check") != "core2025.resolve_surface_areas":
                continue
            area = "NASA" if obs["property"].startswith("nonaccessible") else "ASA"
            decision = next(d for d in decisions if d["area"] == area)
            if decision["decision"] not in {
                "zero_invariant",
                "declared_consistent",
                "reversed_consistent",
                "both_consistent_declared_retained",
            }:
                continue
            role = "gravimetric_field" if obs["unit"] == "m^2/g" else "volumetric_field"
            field = "Zeopp." + decision[role]
            value = number(lookup(fields, field))
            if value is None or value < 0:
                continue
            obs["context"].update(
                geometry_check=decision,
                coordinate_payload_sha256=geometry["payload_sha256"],
                value_field=field,
                previous_status=obs["status"],
            )
            obs.update(value=value, status="interpreted")
    return observations
