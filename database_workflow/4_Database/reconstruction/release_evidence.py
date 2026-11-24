"""Recheck saved pairwise evidence without repeating coordinate calculations."""

from linking.evidence import audit as audit_rows
from linking.evidence import bundle_rows
from support.project import BASE, check_inputs, digest, load

from reconstruction.relationships import ARTIFACT, CONFIG


def audit():
    """Verify the bundle, unique IDs, endpoint coverage and every decision rule.

    Coordinate hashes are checked against PostgreSQL during installation. This
    pass checks the saved measurements and never treats a timeout as a mismatch.
    """
    check_inputs([ARTIFACT])
    config = load(BASE / CONFIG)
    if digest(BASE / ARTIFACT) != config["sha256"]:
        raise ValueError("Relationship bundle/configuration checksum mismatch")
    return audit_rows(bundle_rows(BASE / ARTIFACT), config)
