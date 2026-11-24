"""Interpret QMOF calculation lineage, provenance and decomposition assertions."""

import re

from interpretation.claims import identifiers, label, reference, relation, scalar
from interpretation.common import lookup

VERSION = "5"


def interpret_fields(output, fields, table):
    """Separate synthesized material claims from computed structural representations."""
    label(
        output,
        fields,
        "info.synthesized",
        "experimentally_synthesized",
        "provider_provenance",
        representation_is_computed=True,
    )
    label(output, fields, "info.source", "provider_origin")
    name = fields.get("name")
    if fields.get("qmof_id") and name:
        reference(
            output,
            name,
            "name",
            "qmof",
            "calculation_input_reference",
            output_qmof_id=fields["qmof_id"],
            input_scope="unrelaxed",
            output_scope="relaxed",
            coordinate_identity=False,
        )
        relation(
            output,
            "calculation_output_reference",
            dict(dataset="qmof", scheme="qmof_id", value=fields["qmof_id"]),
            "qmof_id",
            fields["qmof_id"],
            input_scope="relaxed",
        )
    for path, role in (
        ("info.mofid.smiles_nodes", "node"),
        ("info.mofid.smiles_linkers", "linker"),
    ):
        label(
            output,
            fields,
            path,
            "chemical_fragment",
            "MOFid",
            role=role,
            quality="provider_decomposition_unvalidated",
            rdkit_required=False,
        )
    label(output, fields, "info.mofid.topology", "topology", "MOFid")
    identifiers(output, fields, {"info.mofid.mofkey": "mofkey"})
    for method in ("pbe", "hle17", "hse06_10hf", "hse06"):
        scalar(
            output,
            fields,
            "outputs." + method + ".bandgap",
            "band_gap",
            "eV",
            dict(
                subject="computed_representation",
                method=method,
                theory=lookup(fields, "inputs." + method + ".theory"),
            ),
            nonnegative=True,
        )
    return


def structure_claims(event):
    """Name calculation inputs/outputs from their explicit QMOF archive folders."""
    locator = event["locator"].replace("!", "/")
    name = locator.rsplit("/", 1)[-1].removesuffix(".cif")
    role = (
        "unrelaxed"
        if "/unrelaxed_structures/" in locator
        else ("relaxed" if "/relaxed_structures/" in locator else None)
    )
    if role is None:
        return []
    scheme = (
        "qmof_id"
        if role == "relaxed" and re.fullmatch(r"qmof-[0-9a-f]+", name)
        else "source_name"
    )
    return [
        dict(scheme=scheme, value=name, scope="structure", representation_role=role)
    ]


def enrich(output, fields, table):
    """Propose provider source counterparts using explicit naming conventions."""
    origin = lookup(fields, "info.source")
    name = fields.get("name")
    if name and origin:
        dataset = {
            "CSD": "csd",
            "CoRE": "core2019",
            "Boyd": "boyd",
            "BW": "boyd",
            "Boyd-Woo": "boyd",
            "BoydWoo": "boyd",
        }.get(origin)
        target_name = name
        if origin == "BoydWoo" and name.startswith("boydwoo_"):
            target_name = name.removeprefix("boydwoo_")
            target_name = re.sub(r"_sym_(\d+)$", r"_sym.\1", target_name)
        elif origin == "CoRE" and name.startswith("core_"):
            target_name = name.removeprefix("core_")
        scheme = "source_name"
        refcode = re.match(r"^([A-Z]{6}(?:\d{2})?)(?=$|_)", name)
        if origin == "CSD" and refcode:
            scheme, target_name = "csd_refcode", refcode[1]
        relation(
            output,
            "reported_calculation_source",
            dict(dataset=dataset, scheme=scheme, value=target_name),
            "name",
            name,
            provider_origin=origin,
            exact_parent="requires_resolution",
        )
