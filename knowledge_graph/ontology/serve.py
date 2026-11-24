#!/usr/bin/env python3
"""Combine the base ontology and extensions, then start a local Ontop endpoint.

Generated ontology, mapping, facts and SQL files stay in the ignored build folder.
Use stack.py from knowledge_graph/ for the complete installation and test flow.
"""

import argparse
import csv
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def merge_ontology(curated_ttl: str, ext_ttl: str) -> str:
    """Turtle allows @prefix again later in a file, so the two files can follow each other.
    The extension's own owl:Ontology statement (with owl:imports of curated-1) is left out."""
    ext, n = re.subn(r"# header-start.*?# header-end\n", "", ext_ttl, flags=re.S)
    if n != 1:
        raise SystemExit("curated-ext.ttl: header markers not found")
    return (
        curated_ttl.rstrip("\n")
        + "\n\n# ---- curated-ext.ttl (merged by serve_ext.py) ----\n"
        + ext
    )


def split_obda(text: str, name: str):
    m = re.search(
        r"\[PrefixDeclaration\]\s*\n(.*?)\n\s*\n\s*\[MappingDeclaration\] @collection \[\[\s*\n(.*)\n\]\]\s*$",
        text,
        flags=re.S,
    )
    if not m:
        raise SystemExit(f"{name}: not in the expected .obda layout")
    prefixes = {}
    for line in m.group(1).splitlines():
        if line.strip():
            key, iri = line.split(None, 1)
            prefixes[key] = iri.strip()
    return prefixes, m.group(2).strip("\n")


def merge_mapping(curated_obda: str, ext_obda: str) -> str:
    p1, body1 = split_obda(curated_obda, "curated mapping.obda")
    p2, body2 = split_obda(ext_obda, "curated-ext.obda")
    for key, iri in p2.items():
        if p1.get(key, iri) != iri:
            raise SystemExit(
                f"prefix {key} means {p1[key]} in curated-1 but {iri} in the extension"
            )
    ids1 = set(re.findall(r"^mappingId\s+(\S+)", body1, flags=re.M))
    ids2 = set(re.findall(r"^mappingId\s+(\S+)", body2, flags=re.M))
    if ids1 & ids2:
        raise SystemExit(f"mapping ids used twice: {sorted(ids1 & ids2)}")
    prefixes = {**p1, **p2}
    head = "[PrefixDeclaration]\n" + "".join(f"{k} {v}\n" for k, v in prefixes.items())
    return (
        head
        + "\n[MappingDeclaration] @collection [[\n"
        + body1
        + "\n\n"
        + body2
        + "\n]]\n"
    )


def inline_units(ext_sql: str, units_csv: Path) -> str:
    """Replace the \\copy line of ext.sql by an INSERT of the rows of units_om.csv."""
    line = re.search(r"^\\copy mofs_ext\.units_om .*$", ext_sql, flags=re.M)
    if not line:
        raise SystemExit("ext.sql: the \\copy line for mofs_ext.units_om was not found")
    q = lambda v: "NULL" if v == "" else "'" + v.replace("'", "''") + "'"
    with open(units_csv, newline="") as f:
        rows = [
            f"({q(r['symbol'])}, {q(r['om_unit'])}, {q(r['status'])}, {q(r['note'])})"
            for r in csv.DictReader(f)
        ]
    insert = (
        "INSERT INTO mofs_ext.units_om(symbol, om_unit, status, note) VALUES\n  "
        + ",\n  ".join(rows)
        + ";"
    )
    return (
        ext_sql[: line.start()]
        + "-- from units_om.csv (written in by serve_ext.py)\n"
        + insert
        + ext_sql[line.end() :]
    )


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--base",
        type=Path,
        default=HERE / "base",
        help="the folder containing the base ontology and mappings",
    )
    p.add_argument(
        "--ontop", help="path to the Ontop launcher (the 'ontop' script of Ontop 5.5)"
    )
    p.add_argument("--properties", help="Private Ontop JDBC properties file")
    p.add_argument("--port", default="18080")
    p.add_argument(
        "--merge-only", action="store_true", help="write results/build/ and stop"
    )
    a = p.parse_args()

    cur = Path(a.base).resolve()
    for f in ("ontology.ttl", "mapping.obda", "lenses.json"):
        if not (cur / f).is_file():
            raise SystemExit(
                f"{cur / f} not found; --base must point at ontology/base/"
            )
    build = ROOT / "results/build"
    build.mkdir(parents=True, exist_ok=True)
    (build / "ontology.ttl").write_text(
        merge_ontology(
            (cur / "ontology.ttl").read_text(),
            (HERE / "extensions/curated-ext.ttl").read_text(),
        )
    )
    (build / "mapping.obda").write_text(
        merge_mapping(
            (cur / "mapping.obda").read_text(),
            (HERE / "extensions/curated-ext.obda").read_text(),
        )
    )
    (build / "ext.sql").write_text(
        inline_units(
            (ROOT / "database/sql/extensions.sql").read_text(),
            HERE / "reference/units_om.csv",
        )
    )
    # Facts for Ontop: the dataset links and the units OM does not have yet (Turtle allows the two files one after the other).
    (build / "facts.ttl").write_text(
        (HERE / "reference/datasets.ttl").read_text().rstrip("\n")
        + "\n\n"
        + (HERE / "extensions/units_extra.ttl").read_text()
    )
    print(
        f"wrote {build / 'ontology.ttl'}, {build / 'mapping.obda'}, {build / 'ext.sql'} and {build / 'facts.ttl'}"
    )
    if a.merge_only:
        return
    if not (a.ontop and a.properties):
        raise SystemExit(
            "--ontop and --properties are needed to start Ontop (or use --merge-only)"
        )
    env = dict(os.environ)
    env["ONTOP_JAVA_ARGS"] = (
        env.get("ONTOP_JAVA_ARGS", "-Xmx4g") + " -Dserver.address=127.0.0.1"
    )
    os.execvpe(
        "bash",
        [
            "bash",
            str(Path(a.ontop).resolve()),
            "endpoint",
            "--mapping",
            str(build / "mapping.obda"),
            "--ontology",
            str(build / "ontology.ttl"),
            "--lenses",
            str(cur / "lenses.json"),
            "--facts",
            str(build / "facts.ttl"),
            "--properties",
            str(Path(a.properties).resolve()),
            "--port",
            a.port,
        ],
        env,
    )


if __name__ == "__main__":
    main()
