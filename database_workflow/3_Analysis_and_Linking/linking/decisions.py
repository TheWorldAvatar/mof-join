"""Classify structural evidence without merging materials or transferring properties."""

import math


def reference_status(request, target):
    """Accept an unambiguous source-local file reference at reference level only.

    This confirms which file a record names. It does not establish coordinate
    equivalence, a measured sample identity or permission to transfer properties.
    """
    if request["relation"] not in {
        "has_structure_file",
        "calculation_input_reference",
        "calculation_output_reference",
    }:
        return "candidate"
    structures = [
        t
        for t in request["targets"]
        if t["kind"] == "structure" and t["dataset"] == request["source_dataset"]
    ]
    if len(structures) == 1 and target == structures[0]:
        return "supported_reference"
    return "candidate"


SUPPORTED = {
    "same_observed_element_coordinates",
    "compatible_framework_and_geometry",
    "same_chemical_periodic_network",
    "coordinate_subset_preparation_relation",
    "provider_calculation_input_output",
}


def maximum_pass(geometry, limit=0.3):
    """Require both directions, including maximum displacement, not RMS alone."""
    if geometry.get("match") is not True:
        return False
    values = [geometry.get(side) for side in ("forward", "reverse")]
    return all(
        isinstance(v, list)
        and len(v) == 2
        and all(
            type(n) in (float, int) and math.isfinite(n) and 0 <= n <= limit for n in v
        )
        for v in values
    )


def classify(relation, evidence, arc=False):
    """Recheck saved positive decisions; timeouts and weak similarities stay out."""
    if relation == "provider_refcode_chemical_conflict":
        return relation, "conflict"
    if relation == "provider_filename_to_retained_structure":
        return relation, "candidate"
    if relation == "provider_calculation_input_output":
        return relation, "supported"
    network = evidence.get("network", {})
    cuts = (
        evidence.get("cutoff_checks", {}) if arc else network.get("cutoff_checks", {})
    )
    count = sum(v.get("match") is True for v in cuts.values())
    if network.get("match") is True:
        count = max(count, 3)
    full = (
        evidence.get("same_reduced_composition") is True
        if arc
        else evidence.get("comparison_scope") == "full"
    )
    if not arc and relation == "coordinate_subset_preparation_relation":
        if maximum_pass(evidence.get("coordinate_containment", {}), 0.001):
            return relation, "supported"
        raise ValueError(
            "Preparation relation lacks strict coordinate-containment evidence"
        )
    if full and maximum_pass(evidence.get("strict_geometry", {}), 0.001):
        return "same_observed_element_coordinates", "supported"
    if full and maximum_pass(evidence.get("geometry", {})) and count >= 2:
        return "compatible_framework_and_geometry", "supported"
    proved_network = network.get("match") is True
    if full and proved_network:
        return "same_chemical_periodic_network", "supported"
    if relation in SUPPORTED:
        raise ValueError("Supported label lacks its required evidence: " + relation)
    return relation, "unresolved" if relation == "unresolved" else "candidate"


def structural_decision(result):
    """Accept only explicitly supported evidence at its tested identity level.

    Strict coordinate acceptance requires both RMS and maximum displacement.
    Network equality is its own relationship, never full coordinate identity.
    Failed, missing and timed-out comparisons remain unresolved.
    """
    if result.get("same_reduced_species_composition") is not True:
        return result.get("relation", "unresolved"), "unresolved"
    if result.get("partial_hydrogen"):
        if maximum_pass(result.get("strict", {}), 0.001):
            return "observed_sites_coordinate_equivalent", "supported"
        return "partial_structure_comparison", "candidate"
    if maximum_pass(result.get("strict", {}), 0.001):
        return "coordinate_equivalent", "supported"
    network = result.get("periodic_graph", {}).get("match") is True
    if network and maximum_pass(result.get("relaxed", {}), 0.3):
        return "compatible_framework_and_geometry", "supported"
    if network:
        return "same_chemical_periodic_network", "supported"
    if result.get("relaxed", {}).get("match"):
        return "geometric_similarity_only", "candidate"
    return "no_positive_match_in_tested_methods", "unresolved"
