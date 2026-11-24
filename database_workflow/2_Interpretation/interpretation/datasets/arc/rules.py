"""Interpret ARC origin labels, representation variants and simulation context."""

import re
from pathlib import PurePosixPath

from interpretation.claims import label, mark, reference, relation, scalar
from interpretation.common import number

VERSION = "5"
PROCESSES = {
    "methane.csv": ("CH4", None, "CH4"),
    "post_comb_vsa-CO2.csv": ("CO2", "N2", "CO2"),
    "post_comb_vsa-N2.csv": ("CO2", "N2", "N2"),
    "pre_comb_4040-CO2.csv": ("CO2", "H2", "CO2"),
    "pre_comb_4040-H2.csv": ("CO2", "H2", "H2"),
    "methane_purification-CO2.csv": ("CO2", "CH4", "CO2"),
    "methane_purification-CH4.csv": ("CO2", "CH4", "CH4"),
    "landfill-CO2.csv": ("CO2", "CH4", "CO2"),
    "landfill-CH4.csv": ("CO2", "CH4", "CH4"),
}


def origin(output, fields, name, field):
    """Read DB0 ancestry while retaining every construction and variant token."""
    prefix = re.match(r"DB(\d+)-", name)
    db = number(fields.get("DB_num"))
    if prefix and db is not None and int(prefix[1]) != db:
        output["issues"].append("origin_prefix_metadata_conflict")
        return
    if (prefix and prefix[1] == "0") or db == 0:
        relation(
            output,
            "reported_source_collection",
            {"dataset": "boyd", "scheme": "collection", "value": "Boyd-Woo"},
            field,
            name,
            origin_token="DB0",
            exact_parent="unresolved",
            evidence="ARC provider DB0 origin convention",
        )
    if prefix:
        # Local construction codes are deliberately not shared across providers.
        label(
            output,
            {field: name},
            field,
            "construction_name",
            "provider_filename",
            origin_token=prefix[0][:-1],
            local_vocabulary="arc",
            full_name_retained=True,
        )
    tokens = re.search(
        r"m(?P<node>\d+)_o(?P<linker1>\d+)(?:_o(?P<linker2>\d+))?"
        r"(?:_f(?P<functionalization>\d+))?_(?P<topology>[A-Za-z0-9]+)",
        name,
    )
    if tokens:
        for meaning, token in tokens.groupdict().items():
            if token is not None:
                label(
                    output,
                    {field: name},
                    field,
                    "construction_" + meaning,
                    "provider_filename",
                    local_vocabulary="arc",
                    token=token,
                    chemical_identity_validated=False,
                )
    if name.endswith("_repeat"):
        reference(
            output,
            name[:-7],
            field,
            "arc",
            "charge_variant_of",
            charge_model="REPEAT",
            missing_parent_allowed=True,
        )


def adsorption(output, fields, filename):
    """Interpret exact provider pressures; never substitute rounded paper values."""
    gas0, gas1, gas = PROCESSES[filename]
    p0, p1, pressure = (number(fields.get(k)) for k in ("p(g0)", "p(g1)", "p/bar"))
    valid = p0 is not None and p0 >= 0 and (gas1 is None or p1 is not None and p1 >= 0)
    total = p0 + (p1 if gas1 else 0) if valid else None
    context = dict(
        subject="source_structure_record",
        method="provider_GCMC",
        gas=gas,
        gas0=gas0,
        gas1=gas1,
        mixture=gas1 is not None,
        temperature_K=number(fields.get("T/K")),
        component_pressure_Pa=pressure * 100000 if pressure is not None else None,
        total_pressure_Pa=total * 100000 if total is not None else None,
        pressure_role="component_partial" if gas1 else "total",
        component_pressures_bar={"g0": p0, "g1": p1},
        component_mole_fraction=pressure / total
        if total and pressure is not None
        else None,
        fugacity_bar=number(fields.get("f/bar")),
        basis="absolute",
        basis_evidence="provider particle loading and GCMC description",
        charge_model="REPEAT",
        source_file=filename,
        protocol_reference="10.1021/acs.chemmater.2c02485 SI Table S6",
    )
    selected = p0 if gas == gas0 else p1
    if pressure is None or selected is None or abs(pressure - selected) > 1e-6:
        output["issues"].append("component_pressure_unresolved_or_conflicting")
        context["pressure_status"] = "unresolved"
    for key in ("p(g0)", "p(g1)", "p/bar", "T/K", "f/bar"):
        if key in fields:
            mark(output, fields, key)
    scalar(output, fields, "mmol/g", "adsorption_uptake", "mmol/g", context)
    scalar(
        output,
        fields,
        "hoa/kcal/mol",
        "heat_of_adsorption",
        "kJ/mol",
        context,
        (4.184, 0),
        "kcal/mol",
    )


def interpret_fields(output, fields, table):
    """Read ancestry and method claims without inferring an exact Boyd counterpart."""
    label(output, fields, "DB_num", "provider_origin_code")
    label(output, fields, "ARC-MOF", "provider_collection_membership")
    filename = PurePosixPath(table["locator"]).name
    if filename == "all_topology_lists.csv":
        for key in ("filename", "Crystalnet", "likely topology"):
            label(
                output,
                fields,
                key,
                "topology",
                "ARC:" + key,
                failed_labels_are_not_topologies=True,
            )
    if filename in PROCESSES:
        adsorption(output, fields, filename)
    return


def enrich(output, fields, table):
    """Add origin and charge-variant candidates from provider filenames."""
    for claim in output["identifiers"]:
        if claim["scheme"] == "source_name":
            origin(output, fields, claim["value"], claim["field"])
