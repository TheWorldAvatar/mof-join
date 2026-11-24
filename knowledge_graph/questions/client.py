"""SPARQL transport, typed answer comparison and rank statistics."""

import json
import math
import urllib.error
import urllib.parse
import urllib.request

NUMBERS = {"integer", "long", "int", "decimal", "double", "float", "nonNegativeInteger"}


def sparql(endpoint, query):
    req = urllib.request.Request(
        endpoint,
        data=urllib.parse.urlencode({"query": query}).encode(),
        headers={"Accept": "application/sparql-results+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=330) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            str(e) + ": " + e.read().decode(errors="replace")[:3000]
        ) from e
    rows = []
    for b in data["results"]["bindings"]:
        row = {}
        for k in data["head"]["vars"]:
            x = b.get(k)
            if x is None:
                row[k] = None
                continue
            typ = x.get("datatype", "").split("#")[-1]
            v = x["value"]
            if typ in NUMBERS:
                v = (
                    int(v)
                    if typ in {"integer", "long", "int", "nonNegativeInteger"}
                    else float(v)
                )
            elif typ == "boolean":
                v = v in ("true", "1")
            row[k] = v
        rows.append(row)
    return rows


def equal(left, right):
    if len(left) != len(right):
        return False
    keys = sorted(set().union(*(r.keys() for r in left + right)))

    def order(row):
        return tuple(
            (0, "")
            if row.get(k) is None
            else (1, float(row[k]))
            if isinstance(row[k], (int, float))
            else (2, str(row[k]))
            for k in keys
        )

    for a, b in zip(sorted(left, key=order), sorted(right, key=order)):
        for k in keys:
            x, y = a.get(k), b.get(k)
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                if isinstance(x, int) and isinstance(y, int):
                    if x != y:
                        return False
                elif not math.isclose(x, y, rel_tol=1e-8, abs_tol=1e-7):
                    return False
            elif x != y:
                return False
    return True


def ranks(xs):
    out = [0.0] * len(xs)
    order = sorted(range(len(xs)), key=xs.__getitem__)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and xs[order[j]] == xs[order[i]]:
            j += 1
        for k in order[i:j]:
            out[k] = (i + j - 1) / 2 + 1
        i = j
    return out


def spearman(rows):
    out = {
        "rows": len(rows),
        "population": "complete nonnegative pairs separately per metric",
    }
    for key in ["pld", "lcd", "void_fraction", "surface_area", "pore_volume"]:
        pairs = [
            (r[key], r["uptake"])
            for r in rows
            if r.get(key) is not None
            and r.get("uptake") is not None
            and r[key] >= 0
            and r["uptake"] >= 0
        ]
        if len(pairs) < 2:
            out[key] = {"status": "insufficient_pairs", "pairs": len(pairs)}
            continue
        rx = ranks([x for x, y in pairs])
        ry = ranks([y for x, y in pairs])
        xm = sum(rx) / len(rx)
        ym = sum(ry) / len(ry)
        den = (sum((x - xm) ** 2 for x in rx) * sum((y - ym) ** 2 for y in ry)) ** 0.5
        out[key] = {
            "pairs": len(pairs),
            "rho": sum((x - xm) * (y - ym) for x, y in zip(rx, ry)) / den
            if den
            else None,
        }
    return out
