"""Interpret Boyd construction labels and method-specific screening quantities."""

import re

from interpretation.claims import label, scalar
from interpretation.common import number

VERSION = "6"
UPTAKE = re.compile(
    r"^(excess_)?(CO2|N2)_(binary_)?uptake_(REPEAT_chg_)?"
    r"P([\d.]+)bar_T([\d.]+)K \[mmol/g\]$"
)


def interpret_fields(output, fields, table):
    """Keep local building-block codes, functionalization and simulation contexts."""
    for observation in output["observations"]:
        if observation["property"] in {
            "pore_limiting_diameter",
            "largest_cavity_diameter",
            "free_path_cavity_diameter",
        }:
            # Header names alone cannot resolve this provider's diameter mapping.
            # Preserve raw values without publishing a guessed reassignment.
            observation.update(
                value=None, status="provider_diameter_mapping_unresolved"
            )
    for field in (
        "metal_linker",
        "organic_linker1",
        "organic_linker2",
        "functional_groups",
        "topology",
    ):
        label(
            output,
            fields,
            field,
            field,
            local_vocabulary="boyd",
            chemical_identity_validated=False,
        )
    for field in fields:
        match = UPTAKE.fullmatch(field)
        if not match:
            continue
        excess, gas, binary, repeat, pressure, temperature = match.groups()
        context = dict(
            subject="source_structure_record",
            method="provider_simulation",
            gas=gas,
            mixture=bool(binary),
            basis="excess" if excess else "absolute",
            basis_evidence="provider_column_convention",
            temperature_K=float(temperature),
            pressure_Pa=float(pressure) * 100000,
            pressure_role="component_partial" if binary else "total",
            charge_model="REPEAT" if repeat else "provider_default_unspecified",
            table=table["locator"],
            subset_copy_candidate="top_MOFs_screening_data.csv" in table["locator"],
        )
        obs = scalar(output, fields, field, "adsorption_uptake", "mmol/g", context)
        if (
            field == "excess_CO2_uptake_P0.15bar_T298K [mmol/g]"
            and number(fields[field]) == 363
            and number(fields.get("void_fraction")) == -1
        ):
            obs.update(
                value=None,
                status="provider_failure_marker",
                evidence={"void_fraction": fields["void_fraction"], "raw_uptake": 363},
            )
    return


def enrich(output, fields, table):
    """Decode source-local construction names as additional comparison evidence."""
    name = fields.get("MOFname")
    if isinstance(name, str):
        match = re.fullmatch(r"str_m(\d+)_o(\d+)_o(\d+)_([a-z0-9]+)_sym\.(\d+)", name)
        if match:
            label(
                output,
                fields,
                "MOFname",
                "construction_name",
                "provider_filename",
                local_vocabulary="boyd",
                node=match[1],
                linkers=[match[2], match[3]],
                topology=match[4],
                variant=match[5],
                chemical_identity_validated=False,
            )
