"""Attach offline publication evidence to exact, checksummed source records."""

import json
import re
from collections import defaultdict

from interpretation.claims import relation
from interpretation.common import file_hash


class Evidence:
    """Read product-scoped or publication-scoped deposits without querying websites."""

    def __init__(self, path, manifest):
        """Require explicit source identity, citation, excerpt and target scheme."""
        self.rows = defaultdict(list)
        self.seen = set()
        self.sha256 = file_hash(path) if path else None
        if not path:
            return
        with path.open() as stream:
            for line in stream:
                row = json.loads(line)
                required = {
                    "dataset",
                    "version",
                    "record_id",
                    "content_sha256",
                    "scope",
                    "citation",
                    "excerpt",
                    "target",
                    "product_label",
                }
                if not required <= row.keys():
                    raise ValueError("Publication evidence is missing required fields")
                if (row["dataset"], row["version"]) != (
                    manifest["dataset"],
                    manifest["version"],
                ):
                    raise ValueError("Publication evidence dataset/version mismatch")
                if row["scope"] not in {"publication", "product"}:
                    raise ValueError("Evidence scope must be publication or product")
                target = row["target"]
                patterns = {
                    "ccdc_deposition": r"\d{5,8}",
                    "cod_deposition": r"\d{7}",
                    "csd_refcode": r"[A-Z]{6}(?:\d{2})?",
                }
                pattern = patterns.get(target.get("scheme"))
                if not pattern or not re.fullmatch(
                    pattern, str(target.get("value", ""))
                ):
                    raise ValueError("Invalid evidence target")
                if not row["citation"] or not row["excerpt"]:
                    raise ValueError(
                        "Evidence requires a citation and supporting excerpt"
                    )
                if row["scope"] == "product" and not row["product_label"]:
                    raise ValueError(
                        "Product-scoped evidence needs the paper product label"
                    )
                self.rows[row["record_id"]].append(row)

    def apply(self, output, event):
        """Add cited relationship candidates; paper deposits never become identities."""
        rows = self.rows.get(event["record_id"], [])
        for row in rows:
            if row["content_sha256"] != event["content_sha256"]:
                raise ValueError("Publication evidence source content mismatch")
            relation(
                output,
                "publication_reports_deposition"
                if row["scope"] == "publication"
                else "product_deposition_candidate",
                row["target"],
                "@publication_evidence",
                row["excerpt"],
                citation=row["citation"],
                scope=row["scope"],
                product_label=row["product_label"],
                evidence_file_sha256=self.sha256,
            )
            self.seen.add(event["record_id"])

    def finish(self):
        """Reject evidence for records absent from this extraction."""
        missing = set(self.rows) - self.seen
        if missing:
            raise ValueError(
                f"Publication evidence has {len(missing)} unmatched source records"
            )
        return dict(
            sha256=self.sha256,
            records=len(self.seen),
            claims=sum(map(len, self.rows.values())),
        )
