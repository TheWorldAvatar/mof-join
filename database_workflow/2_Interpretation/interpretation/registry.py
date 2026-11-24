"""Compose required field interpretation with optional source enrichment."""

from dataclasses import dataclass

from interpretation.common import result
from interpretation.datasets.arc import rules as arc
from interpretation.datasets.bio import rules as bio
from interpretation.datasets.boyd import rules as boyd
from interpretation.datasets.core2019 import rules as core2019
from interpretation.datasets.core2025 import rules as core2025
from interpretation.datasets.csd import rules as csd
from interpretation.datasets.mofsimplify import rules as mofsimplify
from interpretation.datasets.mofxdb import rules as mofxdb
from interpretation.datasets.nist import rules as nist
from interpretation.datasets.park import rules as park
from interpretation.datasets.qmof import rules as qmof
from interpretation.datasets.synmof import rules as synmof
from interpretation.datasets.ws24 import rules as ws24
from interpretation.mapping import DATASETS, FieldMapping

SOURCES = {
    "arc": arc,  # Required adsorption context; optional origin/variant clues.
    "bio": bio,  # Required component scope for toxicity observations.
    "boyd": boyd,  # Required failure/context checks; optional name decoding.
    "core2019": core2019,  # Required density/topology meaning; optional CSD links.
    "core2025": core2025,  # Required dimensional checks; optional CSD links.
    "csd": csd,  # Required crystallographic provenance.
    "mofsimplify": mofsimplify,  # Required density checks; optional CoRE links.
    "mofxdb": mofxdb,  # Required collection labels; optional parent links.
    "nist": nist,  # Required curve subjects, species and measurement context.
    "park": park,  # Required procedure context; optional reference-text clues.
    "qmof": qmof,  # Required calculation roles; optional source counterparts.
    "synmof": synmof,  # Required synthesis fields; optional CoRE/reference clues.
    "ws24": ws24,  # Required stability context; optional provenance-text clues.
}


@dataclass
class Interpreter:
    """Apply a basic mapping, required complex checks and optional enrichment."""

    mapping: object = None
    source: object = None
    enrichment: bool = True

    @property
    def VERSION(self):
        """Identify the complete choice of mapping, checks and enrichment mode."""
        mapping = self.mapping.version if self.mapping else "unmapped"
        checks = self.source.VERSION if self.source else "none"
        return f"mapping-{mapping}:checks-{checks}:enrichment-{int(self.enrichment)}"

    def interpret(self, fields, table):
        """Interpret values before considering extra cross-checking information."""
        if self.mapping is None:
            output = result()
            output["issues"].append("no_dataset_interpretation_rules")
            return output
        output = self.mapping.interpret(fields, table)
        if self.source:
            mapped_fields = {item["field"] for item in output["observations"]}
            mapped_count = len(output["observations"])
            self.source.interpret_fields(output, fields, table)
            checked_fields = {
                item["field"] for item in output["observations"][mapped_count:]
            }
            overlap = mapped_fields & checked_fields
            if overlap:
                raise ValueError(
                    "Fields defined in both YAML and complex checks: "
                    + ", ".join(sorted(overlap))
                )
            if self.enrichment and hasattr(self.source, "enrich"):
                self.source.enrich(output, fields, table)
        for key in ("recognized_fields", "partially_interpreted_fields", "issues"):
            output[key] = sorted(set(output[key]))
        return output

    def structure_claims(self, event):
        """Apply required source file roles independently of enrichment settings."""
        if self.source and hasattr(self.source, "structure_claims"):
            return self.source.structure_claims(event)
        if self.mapping is None:
            return []
        from interpretation.structures import filename_claim

        return filename_claim(event)


def resolve(dataset, requested="auto", mapping_path=None, enrichment=True):
    """Use a supplied or built-in field mapping; unknown fields stay unresolved."""
    if not isinstance(enrichment, bool):
        raise ValueError("enrichment must be true or false")
    if requested == "generic":
        if mapping_path:
            raise ValueError(
                "Use auto with a mapping; generic means unresolved inspection"
            )
        return "generic", Interpreter(enrichment=False)
    key = dataset if requested == "auto" else requested
    if requested != "auto" and key not in SOURCES:
        raise ValueError(f"Unknown interpretation adapter: {key}")
    path = mapping_path or DATASETS / key / "fields.yaml"
    if not mapping_path and not path.is_file():
        return "generic", Interpreter(enrichment=False)
    mapping = FieldMapping(path)
    if mapping.dataset != key:
        raise ValueError(
            "Field mapping dataset does not match the selected interpreter"
        )
    return key, Interpreter(mapping, SOURCES.get(key), enrichment)
