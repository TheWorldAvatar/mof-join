"""Compare composition and coordinates; test periodic graphs when needed.

Evidence is written separately. This command never changes material IDs or transfers
properties. Missing hydrogen, disconnected graphs and timeouts remain explicit.
"""

import collections
import json
import math
import signal
import zlib
from pathlib import Path

from runtime.files import load

from geometry.graph_search import compare_payload_graphs
from geometry.periodic_graph import structure

CONFIG = Path(__file__).resolve().parent


def reduced_species(payload):
    data = json.loads(zlib.decompress(payload))
    counts = collections.Counter(data["labels"][k] for k in data["kinds"])
    factor = math.gcd(*counts.values())
    return sorted((species, count // factor) for species, count in counts.items())


def deadline(seconds, function):
    def expired(*_):
        raise TimeoutError("phase time budget exceeded")

    old = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return function()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def incomplete_hydrogen(metadata):
    """Both the quality and hydrogen-policy columns qualify observed-site identity."""
    text = " ".join(
        str(metadata.get(k, "")).lower() for k in ("quality", "hydrogen_policy")
    )
    return any(
        token in text for token in ("incomplete", "uncertain", "heavy", "missing_h")
    )


def comparison_metric(a, b, options, payloads=None):
    from pymatgen.core.structure_matcher import SpeciesComparator, StructureMatcher

    if payloads is None:
        matcher = StructureMatcher(**options, comparator=SpeciesComparator())
    else:
        from geometry.prepared_matcher import PreparedMatcher

        matcher = PreparedMatcher(
            payloads, (a, b), **options, comparator=SpeciesComparator()
        )
    forward, reverse = matcher.get_rms_dist(a, b), matcher.get_rms_dist(b, a)

    # Match acceptance uses RMS distance. Maximum displacement is reported
    # separately as a stricter diagnostic, without changing acceptance.
    def valid(result):
        """Check that a match has finite distances within the configured RMS limit."""
        return (
            result is not None
            and all(math.isfinite(float(v)) for v in result)
            and float(result[0]) <= options["stol"] + 1e-12
        )

    return {
        "match": valid(forward) and valid(reverse),
        "maximum_displacement_within_stol": bool(
            valid(forward)
            and valid(reverse)
            and max(float(forward[1]), float(reverse[1])) <= options["stol"] + 1e-12
        ),
        "acceptance_statistic": "bidirectional_normalized_RMS",
        "forward": None if forward is None else list(map(float, forward)),
        "reverse": None if reverse is None else list(map(float, reverse)),
    }


def compare_payloads(left, right, timeout=30, partial_hydrogen=False, max_sites=0):
    """Compare composition, exact coordinates and bounded graph/geometry evidence."""
    decoded = [json.loads(zlib.decompress(p)) for p in (left, right)]
    partial_hydrogen = partial_hydrogen or any(
        p.get("partial_hydrogen", False) for p in decoded
    )
    policy = load(CONFIG / "comparison.json")
    if policy["graph_cutoffs"] != [1.1, 1.2, 1.3]:
        raise ValueError("Graph cutoffs differ from the bundled proof kernel")
    result = dict(
        policy=policy["policy"],
        per_phase_timeout_seconds=timeout,
        partial_hydrogen=partial_hydrogen,
        automatic_merge=False,
        settings=policy,
        max_sites=max_sites,
    )
    if reduced_species(left) != reduced_species(right):
        result.update(
            status="requires_framework_comparison",
            relation="different_full_composition",
            note="Composition difference is not proof of distinct framework identity",
        )
        return result
    result["same_reduced_species_composition"] = True
    if left == right:
        result.update(
            status="completed",
            relation="observed_sites_coordinate_equivalent"
            if partial_hydrogen
            else "coordinate_equivalent",
            strict=dict(
                match=True,
                forward=[0.0, 0.0],
                reverse=[0.0, 0.0],
                maximum_displacement_within_stol=True,
                method="identical_normalized_coordinate_payload",
            ),
            periodic_graph=dict(status="not_needed_for_exact_coordinate_identity"),
        )
        return result
    sites = [len(p["kinds"]) for p in decoded]
    if max_sites and max(sites) > max_sites:
        result.update(
            status="deferred_by_site_limit", relation="unresolved", sites=sites
        )
        return result
    a, b = structure(left), structure(right)
    for mode in ("strict", "relaxed"):
        try:
            result[mode] = deadline(
                timeout, lambda: comparison_metric(a, b, policy[mode], (left, right))
            )
        except Exception as error:
            result[mode] = dict(
                status="timeout" if isinstance(error, TimeoutError) else "error",
                error=str(error)[:300],
            )
        if mode == "strict" and result[mode].get("maximum_displacement_within_stol"):
            result.update(
                status="completed",
                relation="observed_sites_coordinate_equivalent"
                if partial_hydrogen
                else "coordinate_equivalent",
                periodic_graph=dict(status="not_needed_for_strict_coordinate_identity"),
            )
            return result
    try:
        result["periodic_graph"] = compare_payload_graphs(left, right, timeout)
    except Exception as error:
        result["periodic_graph"] = dict(
            status="timeout" if isinstance(error, TimeoutError) else "withheld",
            error=str(error)[:300],
        )
    if result["periodic_graph"].get("match"):
        relation = "same_chemical_periodic_network"
    elif result.get("relaxed", {}).get("match"):
        relation = "geometric_similarity_only"
    else:
        relation = "no_positive_match_in_tested_methods"
    incomplete = any(
        result[k].get("status") in {"timeout", "error", "withheld"}
        for k in ("strict", "relaxed", "periodic_graph")
    )
    result.update(
        relation=relation,
        status="incomplete" if incomplete else "completed",
        note=(
            "Network equality and scaled similarity are distinct "
            "from coordinate/sample identity"
        ),
    )
    return result
