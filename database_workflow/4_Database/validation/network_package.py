"""Verify every network row against the links-and-local-analysis-only policy."""

import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reconstruction.network_contract import EXPORTS, POLICY, POLICY_VERSION
from reconstruction.network_policy import check_row
from support.project import digest, write_json


def verify(root, allow_pending=False):
    """Check all files, decoded rows and permitted fields with bounded memory."""
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["kind"] != "accepted_framework_network":
        raise ValueError("Not an accepted Framework network")
    if (manifest.get("schema_version"), manifest.get("content_policy")) != (
        POLICY_VERSION,
        POLICY,
    ):
        raise ValueError(
            "Legacy package does not meet the source-data exclusion policy"
        )
    statuses = {"complete", "verifying"} if allow_pending else {"complete"}
    if manifest["status"] not in statuses:
        raise ValueError("Network export has not completed")
    if set(manifest["files"]) != set(EXPORTS):
        raise ValueError("Network file inventory differs from the export contract")
    permitted = {"manifest.json", "datasets.json", "audit.json", "integrity.json"}
    permitted.update(item["file"] for item in manifest["files"].values())
    if {p.name for p in root.iterdir()} - permitted:
        raise ValueError("Unregistered files in network package")
    if digest(root / "datasets.json") != manifest["dataset_contract_sha256"]:
        raise ValueError("Source contract checksum differs")
    audited, fragments, fragment_groups = {}, 0, set()
    # Validate decomposition origins before checking their fragment outputs.
    ordered = sorted(manifest["files"], key=lambda n: (n != "fragment_runs", n))
    for name in ordered:
        item = manifest["files"][name]
        if Path(item["file"]).name != item["file"]:
            raise ValueError("Invalid package filename")
        path = root / item["file"]
        if path.stat().st_size != item["bytes"] or digest(path) != item["sha256"]:
            raise ValueError("Export checksum differs: " + name)
        count, size, checksum = 0, 0, hashlib.sha256()
        with gzip.open(path, "rb") as stream:
            for line in stream:
                count += 1
                size += len(line)
                checksum.update(line)
                row = json.loads(line)
                try:
                    check_row(name, row)
                    if name == "fragment_runs":
                        fragment_groups.add(row["group_id"])
                    elif name == "fragment_outputs":
                        if row["group_id"] not in fragment_groups:
                            raise ValueError(
                                "Fragment lacks a verified local calculation"
                            )
                        fragments += 1
                except ValueError as error:
                    raise ValueError(f"{name}, row {count}: {error}") from error
        if (count, size, checksum.hexdigest()) != (
            item["rows"],
            item["decoded_bytes"],
            item["decoded_sha256"],
        ):
            raise ValueError("Decoded export count or checksum differs: " + name)
        audited[name] = count
        print(f"Verified content: {name} ({count} rows)", flush=True)
    report = dict(
        policy=POLICY,
        verified_files=len(audited),
        scanned_rows=sum(audited.values()),
        rows=audited,
        local_fragment_outputs=fragments,
        local_scalar_results=audited["calculated_observations"],
        compressed_bytes=sum(x["bytes"] for x in manifest["files"].values()),
        source_contract_verified=True,
        all_export_checksums_verified=True,
        all_rows_pass_content_policy=True,
        value_replay_verified=False,
    )
    write_json(root / "integrity.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    print(json.dumps(verify(parser.parse_args().package), indent=2))
