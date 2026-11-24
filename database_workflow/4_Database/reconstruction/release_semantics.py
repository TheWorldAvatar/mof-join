"""Bind saved normalized observations to their acceptance and context rules."""

from support.project import BASE, digest, write_json

# These rules operate on the saved normalized observations. Fresh source
# adapters are intentionally not substituted during exact release replay.
RULE_FILES = (
    "4_Database/schema/schema.sql",
    "4_Database/support/postgres.py",
    "4_Database/reconstruction/acceptance.py",
    "4_Database/reconstruction/acceptance_rules.sql",
    "4_Database/reconstruction/context.py",
    "4_Database/reconstruction/repair_context.sql",
    "4_Database/reconstruction/quality.py",
    "4_Database/reconstruction/repair_quality.sql",
    "4_Database/reconstruction/repair_density_methods.sql",
    "4_Database/reconstruction/relationships.py",
    "4_Database/reconstruction/relationships.sql",
)


def prepare(inputs, output):
    """Record exactly which semantic rules and stored observations will be used."""
    result = {
        "mode": "saved_normalized_observations",
        "release": inputs["release"],
        "rules": {name: digest(BASE / name) for name in RULE_FILES},
        "context": ["units", "methods", "conditions", "assignment_scope"],
        "fresh_interpretation": False,
        "boundary": (
            "Fresh adapter outputs do not replace saved observations in this mode. "
            "Predictions, reference associations and measured samples stay distinct."
        ),
    }
    write_json(output / "semantics.json", result)
    return result
