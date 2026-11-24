"""Verify configured source bytes and freeze the inputs and scientific tool settings."""

import argparse
import importlib.metadata
import json
import shutil
import sys
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(BASE / p) for p in ("1_Extraction", "3_Analysis_and_Linking")]
from adapters.config import load, sha256
from adapters.validation import check_sources
from structure_descriptors.runner import method_signature, settings


def main():
    """Write a new immutable run-input inventory; never rewrite source data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--features-config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    datasets = load(args.config)
    configs = settings(args.features_config)
    methods = {name: method_signature(name, cfg)[1] for name, cfg in configs.items()}
    args.output.mkdir(parents=True, exist_ok=False)
    files = check_sources(datasets, workers=4)
    config = yaml.safe_load(args.config.read_text())
    config["root"] = str(datasets[0]["root"])
    (args.output / "datasets.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
    shutil.copyfile(args.features_config, args.output / "features.yaml")
    code = {}
    for folder in (
        "1_Extraction",
        "2_Interpretation",
        "3_Analysis_and_Linking",
        "4_Database",
    ):
        for path in (BASE / folder).rglob("*"):
            if path.suffix in {".py", ".jl", ".yaml", ".json", ".sql", ".txt"}:
                code[str(path.relative_to(BASE))] = sha256(path)
    packages = {
        item.metadata["Name"]: item.version
        for item in importlib.metadata.distributions()
    }
    inventory = dict(
        status="verified",
        files=files,
        bytes=sum(f["bytes"] for f in files),
        datasets={d["id"]: d["version"] for d in datasets},
        source_config_sha256=sha256(args.config),
        frozen_config_sha256=sha256(args.output / "datasets.yaml"),
        features_config_sha256=sha256(args.output / "features.yaml"),
        methods=methods,
        code_sha256=code,
        python=sys.version,
        packages=packages,
        free_disk_bytes=shutil.disk_usage(args.output).free,
    )
    (args.output / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: inventory[k]
                for k in ("status", "bytes", "datasets", "free_disk_bytes")
            }
        )
    )


if __name__ == "__main__":
    main()
