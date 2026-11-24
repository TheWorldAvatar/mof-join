"""Allow explicitly validated implementation changes without relabelling evidence."""

import json
from pathlib import Path

from runtime.files import digest

from linking.decisions import structural_decision


def reusable_result(result):
    """Preserve supported evidence; retry unresolved limited or failed searches."""
    if structural_decision(result)[1] == "supported":
        return True
    if result.get("status") not in {"completed", "requires_framework_comparison"}:
        return False
    return result.get("periodic_graph", {}).get("status") not in {
        "mapping_limit",
        "timeout",
        "error",
        "withheld",
    }


def allowed_policies(cache, current, compatibility=None):
    """Require exact cache/code hashes and passing comparison validation reports.

    A compatibility file is an explicit review decision, not an automatic claim
    that arbitrary code changes are safe. Original evidence keeps its signature.
    """
    allowed = {current}
    if compatibility is None:
        return allowed
    if cache is None:
        raise ValueError("Comparison compatibility requires a cache")
    path = Path(compatibility)
    review = json.loads(path.read_text())
    version = review.get("schema_version")
    if version not in {1, 2} or review.get("current_policy") != current:
        raise ValueError("Comparison compatibility does not cover current code")
    if review.get("cache_sha256") != digest(Path(cache)):
        raise ValueError("Comparison compatibility does not cover this cache")
    if not review.get("validation") or not review.get("reason"):
        raise ValueError("Comparison compatibility requires recorded validation")
    for report in review["validation"]:
        file = path.parent / report["file"]
        if digest(file) != report["sha256"]:
            raise ValueError("Comparison validation report changed")
        results = json.loads(file.read_text())
        if results.get("lost_supported_matches") != 0:
            raise ValueError("Comparison validation lost supported matches")
    previous = (
        [review["previous_policy"]] if version == 1 else review.get("previous_policies")
    )
    if (
        not isinstance(previous, list)
        or not previous
        or not all(isinstance(value, str) and value for value in previous)
    ):
        raise ValueError("Comparison compatibility requires previous policy signatures")
    allowed.update(previous)
    return allowed
