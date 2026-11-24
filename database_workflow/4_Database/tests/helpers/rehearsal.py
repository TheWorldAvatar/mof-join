"""Re-extract bounded diagnostic samples using the normal source readers."""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BASE / "1_Extraction"))
import extract
from adapters.config import load, sha256
from adapters.output import Sink


def stem(value):
    """Normalize a source file basename for sampling, never for material identity."""
    name = str(value).rsplit("!", 1)[-1].rsplit("/", 1)[-1]
    return re.sub(r"\.(?:cif|json)$", "", name, flags=re.I)


def tokens(value, depth=0):
    """Collect short identifier-like strings without traversing atom arrays."""
    if isinstance(value, str) and len(value) < 300:
        yield stem(value)
    elif depth < 4 and isinstance(value, dict):
        for item in value.values():
            yield from tokens(item, depth + 1)
    elif depth < 4 and isinstance(value, (list, tuple)) and len(value) < 500:
        for item in value:
            yield from tokens(item, depth + 1)


def choose(manifests, count):
    """Mix dispersed, large and shared-refcode files; preserve a selection ledger."""
    files = {
        name: [r for r in m["members"] if r["format"] == ".cif" and r["sha256"]]
        for name, m in manifests.items()
    }
    selections = {}
    reasons = {}
    refs = {}
    for name, rows in files.items():
        selected = {}
        for reason, ordered, budget in (
            ("dispersed_hash_sample", sorted(rows, key=lambda r: r["sha256"]), count),
            ("large_file_stress", sorted(rows, key=lambda r: -r["bytes"]), 3),
        ):
            for row in ordered[:budget]:
                key = (row["artifact"], row["locator"])
                selected[key] = row
                reasons[(name, *key)] = reason
        selections[name] = selected
        refs[name] = {}
        for row in rows:
            match = re.match(r"([A-Z]{6}(?:\d{2})?)(?:_|$)", stem(row["locator"]))
            if match:
                refs[name].setdefault(match[1], row)
    shared = set(refs.get("csd", {})) & set(refs.get("core2019", {}))
    shared = sorted(shared, key=lambda x: hashlib.sha256(x.encode()).hexdigest())[:12]
    for name in refs:
        for ref in shared:
            if ref in refs[name]:
                row = refs[name][ref]
                key = (row["artifact"], row["locator"])
                selections[name][key] = row
                reasons[(name, *key)] = "shared_refcode_diagnostic"

    # Filename similarity supplies test candidates only: local construction codes
    # and functionalization tokens must not be treated as proven parentage.
    def construction(row):
        value = stem(row["locator"])
        value = re.sub(r"^(?:DB0-|str_)", "", value)
        value = value.removesuffix("_repeat").replace("_f0_", "_")
        return value.replace("_sym.", ".sym.")

    boyd = {construction(r): r for r in files.get("boyd", [])}
    pairs = 0
    for row in files.get("arc", []):
        if not stem(row["locator"]).startswith("DB0-"):
            continue
        key = construction(row)
        if key not in boyd:
            continue
        for name, item in (("arc", row), ("boyd", boyd.pop(key))):
            local = (item["artifact"], item["locator"])
            selections[name][local] = item
            reasons[(name, *local)] = "unvalidated_filename_candidate"
        pairs += 1
        if pairs == 12:
            break
    return {
        name: [
            dict(row, selection_reason=reasons[(name, *key)])
            for key, row in sorted(selected.items())
        ]
        for name, selected in selections.items()
    }


class SampleSink(Sink):
    """Retain selected records; consume all rows through the production readers."""

    def __init__(self, dataset, path=None):
        super().__init__(dataset, path)
        plan = dataset["rehearsal"]
        self.selected = {(r["artifact"], r["locator"]) for r in plan["structures"]}
        self.names = {stem(r["locator"]) for r in plan["structures"]}
        self.names.update(plan["shared_names"])
        self.table_counts = {
            (r["artifact"], r["locator"]): r["row_count"] for r in plan["tables"]
        }
        self.sampling = []

    def table(self, name, fmt, rows, headers, role):
        """Select positions and structure-associated rows; retain original locators."""
        expected = self.table_counts.get((self.artifact["file"], name))
        positions = {1, 2, 3}
        if expected:
            positions.update(max(1, int(expected * q)) for q in (0.25, 0.5, 0.75, 1))
        selected = []
        matches = Counter()
        total = 0

        def sample():
            nonlocal total
            for total, item in enumerate(rows, 1):
                locator, payload = (
                    item if isinstance(item, tuple) else (str(total), item)
                )
                matched = ({stem(locator)} | set(tokens(payload))) & self.names
                keep = total in positions or any(matches[k] < 2 for k in matched)
                if keep:
                    matches.update(matched)
                    selected.append(dict(ordinal=total, locator=locator))
                    yield locator, payload

        super().table(name, fmt, sample(), headers, role)
        if expected is not None and expected != total:
            raise ValueError("Source table count changed: " + name)
        self.sampling.append(
            dict(
                artifact=self.artifact["file"],
                locator=name,
                original_rows=total,
                retained=selected,
            )
        )

    def member(self, name, size, kind, disposition, sha=None):
        """Read all members but emit only selected coordinate references."""
        if kind == ".cif" and (self.artifact["file"], name) not in self.selected:
            self.counts["rehearsal_unselected_structure"] += 1
            return
        super().member(name, size, kind, disposition, sha)

    def summary(self):
        """Make the diagnostic subset explicit in the extraction manifest."""
        result = super().summary()
        result["rehearsal_sampling"] = self.sampling
        result["rehearsal_code_sha256"] = sha256(Path(__file__))
        return result


def worker(dataset, output, config_sha):
    """Use ordinary adapters in a separate process with a sampling output sink."""
    extract.Sink = SampleSink
    return extract.worker(dataset, output, False, config_sha)


def main():
    """Create an explicit rehearsal configuration and fresh sampled extraction."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--structures", type=int, default=24)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    datasets = load(args.config)
    manifests = {
        d["id"]: json.loads((args.inventory / d["id"] / "manifest.json").read_text())
        for d in datasets
    }
    chosen = choose(manifests, args.structures)
    args.output.mkdir(parents=True, exist_ok=False)
    document = yaml.safe_load(args.config.read_text())
    document["root"] = str(datasets[0]["root"])
    for d in document["datasets"]:
        d["version"] += "; diagnostic rehearsal subset"
    config = args.output / "datasets.yaml"
    config.write_text(yaml.safe_dump(document, sort_keys=False))
    definitions = load(config)
    plan = dict(
        policy="diagnostic stratified subset; not a random coverage estimate",
        source_config_sha256=sha256(args.config),
        structures=chosen,
    )
    (args.output / "selection.json").write_text(json.dumps(plan, indent=2))
    shared = sorted(
        {stem(r["locator"]).split("_", 1)[0] for rows in chosen.values() for r in rows}
    )
    for d in definitions:
        d["rehearsal"] = dict(
            structures=chosen[d["id"]],
            shared_names=shared,
            tables=manifests[d["id"]]["tables"],
        )
    extraction = args.output / "1_Extraction"
    extraction.mkdir()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {
            pool.submit(worker, d, extraction, sha256(config)): d["id"]
            for d in definitions
        }
        results = {}
        for future in as_completed(jobs):
            name = jobs[future]
            results[name] = future.result()
            print(json.dumps(results[name]), flush=True)
    (args.output / "extraction_summary.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
