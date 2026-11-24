"""Interpret CoRE preparation labels and provider-to-CSD mapping claims."""

import re

from interpretation.claims import label, mark, reference, relation

PREPARATION = {
    "ASR": "all_solvent_removed",
    "FSR": "free_solvent_removed",
    "All Solvent Removed": "all_solvent_removed",
    "Free Solvent Removed": "free_solvent_removed",
}


def interpret_metadata(output, fields, table):
    """Read preparation and topology meanings independently of cross-source linking."""
    for key in ("Extension", "unmodified", "from_CSD", "FSR_overlap", "Source"):
        label(
            output,
            fields,
            key,
            "preparation" if key == "Extension" else key,
            definition=PREPARATION.get(str(fields.get(key)), "provider_reported"),
        )
    match = re.search(r"(?:^|[/!_-])(ASR|FSR)(?:[_/.-]|$)", table["locator"])
    if match:
        label(
            output,
            {"@table": table["locator"]},
            "@table",
            "preparation",
            definition=PREPARATION[match[1]],
        )
    if table["locator"].endswith("topologies_individual_with_domains.tsv"):
        label(
            output,
            fields,
            "topology",
            "topology",
            "provider_topology",
            ring_cutoff=fields.get("ring_cutoff"),
            catenated_copies=fields.get("catenated_copies"),
        )
        for key in ("ring_cutoff", "catenated_copies"):
            label(output, fields, key, key, "provider_topology")


def enrich_links(output, fields, table, dataset):
    """Propose CSD and topology source-record relationships."""
    for key in ("Matched_CSD_of_CoRE", "Possible_List_CSD_of_CoRE"):
        raw = fields.get(key)
        if not isinstance(raw, str):
            continue
        mark(output, fields, key)
        for ref in re.findall(r"\b[A-Z]{6}(?:\d{2})?\b", raw):
            relation(
                output,
                "provider_csd_mapping",
                dict(dataset="csd", scheme="csd_refcode", value=ref),
                key,
                raw,
                provider_certainty="possible"
                if key.startswith("Possible")
                else "matched",
                processing_does_not_imply_coordinate_identity=True,
            )
    if dataset == "core2025" and fields.get("refcode"):
        raw = str(fields["refcode"])
        match = re.match(r"^([A-Z]{6}(?:\d{2})?)(?=$|[_ .])", raw)
        if match:
            relation(
                output,
                "provider_csd_mapping",
                dict(dataset="csd", scheme="csd_refcode", value=match[1]),
                "refcode",
                raw,
                processing_label=fields.get("Extension"),
            )
    if table["locator"].endswith("topologies_individual_with_domains.tsv"):
        reference(
            output,
            fields.get("filename"),
            "filename",
            "core2019",
            "describes_source_structure",
        )
