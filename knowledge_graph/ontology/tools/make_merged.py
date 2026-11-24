#!/usr/bin/env python3
"""Export the merged ontology as Turtle and RDF/XML in ignored results/build/.

Run: python3 -m ontology.tools.make_merged --base ontology/base
The RDF/XML export requires rdflib; endpoint serving does not.
"""

import argparse
import re
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
HEADER = """<https://www.theworldavatar.com/kg/ontomofs/curated> a owl:Ontology ;
    owl:versionInfo "retained-release-interface-v1" ;
    rdfs:label "OntoMOFs (curated)" ;
    rdfs:comment "The base ontology of the aggregated MOF database, with OM units, PROV-O provenance, Node and Linker building units, definitions, domains, overlaps with The World Avatar ontologies, and the coordinate checksum. No coordinates are in the graph." .
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--base",
        type=Path,
        default=HERE / "base",
        help="the folder containing the base ontology.ttl",
    )
    a = p.parse_args()
    cur = (Path(a.base) / "ontology.ttl").read_text()
    cur, n1 = re.subn(
        r"^<https://www\.theworldavatar\.com/kg/ontomofs/curated> a owl:Ontology .*?\.\n",
        HEADER,
        cur,
        count=1,
        flags=re.M,
    )
    ext, n2 = re.subn(
        r"# header-start.*?# header-end\n",
        "",
        (HERE / "extensions/curated-ext.ttl").read_text(),
        flags=re.S,
    )
    if n1 != 1 or n2 != 1:
        raise SystemExit(
            "ontology header not found in ontology/base/ontology.ttl or curated-ext.ttl"
        )
    out = HERE.parent / "results/build"
    out.mkdir(parents=True, exist_ok=True)
    ttl = (
        cur.rstrip("\n")
        + "\n\n# ---- curated-ext.ttl (merged by make_merged.py) ----\n"
        + ext
    )
    ttl = (
        ttl.rstrip("\n")
        + "\n\n# ---- units_extra.ttl: units OM does not have yet (merged by make_merged.py) ----\n"
        + (HERE / "extensions/units_extra.ttl").read_text()
    )
    (out / "ontomofs-curated.ttl").write_text(ttl)
    print("wrote", out / "ontomofs-curated.ttl")
    try:
        import rdflib
    except ImportError:
        raise SystemExit(
            "rdflib missing: the .ttl is written; pip install rdflib for the .owl"
        )
    g = rdflib.Graph()
    g.parse(data=ttl, format="turtle")
    g.serialize(out / "ontomofs-curated.owl", format="xml")
    print("wrote", out / "ontomofs-curated.owl", f"({len(g)} triples)")


if __name__ == "__main__":
    main()
