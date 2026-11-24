"""Exact verification of a proposed isomorphism of coloured periodic graphs.

Identity level: chemical periodic network, not geometry/stereochemical identity.
All three bond cutoffs are encoded on each edge. The quotient must be simple,
connected and rank three. Parallel/self edges, disorder and other cases are
withheld, not simplified. A common integer unimodular change of lattice basis
and integer per-atom cell shifts must explain EVERY translated bond.
"""

import hashlib
import json
import signal
import time
import zlib
from collections import deque
from functools import lru_cache

import networkx as nx
import numpy as np

FACTORS = (1.1, 1.2, 1.3)
POLICY = "chemical-periodic-network-v1-all-three-cutoffs"


def integer_determinant(matrix):
    a, b, c = matrix
    return (
        int(a[0]) * (int(b[1]) * int(c[2]) - int(b[2]) * int(c[1]))
        - int(a[1]) * (int(b[0]) * int(c[2]) - int(b[2]) * int(c[0]))
        + int(a[2]) * (int(b[0]) * int(c[1]) - int(b[1]) * int(c[0]))
    )


@lru_cache(maxsize=16)
def structure(payload):
    from pymatgen.core import Element, Lattice, Species, Structure

    p = json.loads(zlib.decompress(payload))
    species = []
    for k in p["kinds"]:
        symbol, charge = p["labels"][k].split(":")
        species.append(Species(symbol, int(charge)) if int(charge) else Element(symbol))
    return Structure(Lattice.from_parameters(*p["cell"]), species, p["fractional"])


@lru_cache(maxsize=16)
def graph(payload):
    from pymatgen.analysis.molecule_structure_comparator import CovalentRadius

    s = structure(payload)
    radii = np.array([CovalentRadius.radius[x.specie.symbol] for x in s])
    ii, jj, shifts, distances = s.get_neighbor_list(2 * max(radii) * max(FACTORS))
    if np.any(distances < 0.25):
        raise ValueError("overlapping_sites")
    g = nx.Graph()
    for i, site in enumerate(s):
        g.add_node(i, species=str(site.specie))
    edges = {}
    for i, j, shift, d in zip(ii, jj, shifts, distances):
        mask = sum(
            1 << k for k, f in enumerate(FACTORS) if d <= f * (radii[i] + radii[j])
        )
        if not mask:
            continue
        i, j = int(i), int(j)
        shift = tuple(map(int, shift))
        if i == j:
            raise ValueError("self_image_edge_requires_multigraph")
        if i > j:
            i, j = j, i
            shift = tuple(-v for v in shift)
        if (i, j) in edges and edges[i, j][0] != shift:
            raise ValueError("parallel_image_edges_require_multigraph")
        edges[i, j] = (shift, mask)
    for (i, j), (shift, mask) in edges.items():
        g.add_edge(i, j, shift=shift, mask=mask)
    if not nx.is_connected(g):
        raise ValueError("disconnected_quotient_withheld")
    # Refinement accelerates isomorphism search; never used as equality proof.
    labels = {i: g.nodes[i]["species"] for i in g}
    for _ in range(3):
        labels = {
            i: hashlib.sha256(
                (
                    labels[i]
                    + "|"
                    + repr(sorted((g.edges[i, j]["mask"], labels[j]) for j in g[i]))
                ).encode()
            ).hexdigest()
            for i in g
        }
    nx.set_node_attributes(g, labels, "colour")
    return g


def shift(g, i, j):
    v = np.asarray(g.edges[i, j]["shift"], dtype=np.int64)
    return v if i < j else -v


def verify_mapping(a, b, mapping):
    """Solve cycle_B = cycle_A U, then verify all edge equations exactly."""
    root = min(a)
    pa = {root: np.zeros(3, dtype=np.int64)}
    pb = {root: np.zeros(3, dtype=np.int64)}
    queue = deque([root])
    while queue:
        i = queue.popleft()
        for j in a[i]:
            if j not in pa:
                pa[j] = pa[i] + shift(a, i, j)
                pb[j] = pb[i] + shift(b, mapping[i], mapping[j])
                queue.append(j)
    x = np.array([pa[i] + shift(a, i, j) - pa[j] for i, j in a.edges], dtype=np.int64)
    y = np.array(
        [pb[i] + shift(b, mapping[i], mapping[j]) - pb[j] for i, j in a.edges],
        dtype=np.int64,
    )
    selected = []
    for k, row in enumerate(x):
        if not np.any(row):
            continue
        if np.linalg.matrix_rank(x[selected + [k]].astype(float)) > len(selected):
            selected.append(k)
            if len(selected) == 3:
                break
    if len(selected) != 3:
        return None
    u = np.linalg.solve(x[selected].astype(float), y[selected].astype(float))
    ui = np.rint(u).astype(np.int64)
    if not np.allclose(u, ui, atol=1e-8, rtol=0):
        return None
    determinant = integer_determinant(ui)
    if abs(determinant) != 1 or not np.array_equal(x @ ui, y):
        return None
    gauges = {i: pb[i] - pa[i] @ ui for i in a}
    for i, j in a.edges:
        if not np.array_equal(
            shift(b, mapping[i], mapping[j]),
            shift(a, i, j) @ ui + gauges[j] - gauges[i],
        ):
            return None
    return dict(
        basis=ui.tolist(),
        determinant=determinant,
        mapping=[mapping[i] for i in sorted(a)],
        cell_shifts=[gauges[i].tolist() for i in sorted(a)],
        edges_verified=a.number_of_edges(),
        cycle_rank=3,
    )


def compare_graphs(a, b, max_mappings=128):
    if len(a) != len(b) or a.number_of_edges() != b.number_of_edges():
        return dict(status="different_quotient", match=False)
    matcher = nx.algorithms.isomorphism.GraphMatcher(
        a,
        b,
        node_match=lambda x, y: x["species"] == y["species"]
        and x["colour"] == y["colour"],
        edge_match=lambda x, y: x["mask"] == y["mask"],
    )
    n = 0
    for mapping in matcher.isomorphisms_iter():
        n += 1
        proof = verify_mapping(a, b, mapping)
        if proof is not None:
            return dict(
                status="verified", match=True, mappings_attempted=n, proof=proof
            )
        if n >= max_mappings:
            return dict(status="mapping_limit", match=False, mappings_attempted=n)
    return dict(
        status="no_periodic_isomorphism_found", match=False, mappings_attempted=n
    )


def compare_graphs_fast(a, b, max_mappings=128):
    """Same proof, faster quotient search using a coloured incidence graph."""
    if len(a) != len(b) or a.number_of_edges() != b.number_of_edges():
        return dict(status="different_quotient", match=False, search="vf2pp_incidence")

    def incidence(g):
        nodes = sorted(g)
        index = {v: i for i, v in enumerate(nodes)}
        h = nx.Graph()
        for i, v in enumerate(nodes):
            h.add_node(
                i, label="atom:" + g.nodes[v]["species"] + ":" + g.nodes[v]["colour"]
            )
        for k, (i, j) in enumerate(g.edges, start=len(nodes)):
            h.add_node(k, label="edge:" + str(g.edges[i, j]["mask"]))
            h.add_edge(index[i], k)
            h.add_edge(k, index[j])
        return h, nodes

    aa, an = incidence(a)
    bb, bn = incidence(b)
    n = 0
    for mapping in nx.vf2pp_all_isomorphisms(aa, bb, node_label="label"):
        n += 1
        atom_mapping = {v: bn[mapping[i]] for i, v in enumerate(an)}
        proof = verify_mapping(a, b, atom_mapping)
        if proof is not None:
            return dict(
                status="verified",
                match=True,
                mappings_attempted=n,
                proof=proof,
                search="vf2pp_incidence",
            )
        if n >= max_mappings:
            return dict(
                status="mapping_limit",
                match=False,
                mappings_attempted=n,
                search="vf2pp_incidence",
            )
    return dict(
        status="no_periodic_isomorphism_found",
        match=False,
        mappings_attempted=n,
        search="vf2pp_incidence",
    )


def pendant_core(g):
    """Contract only acyclic terminal branches for quotient SEARCH.

    No atoms or edges are removed from the final periodic certificate. Arbitrary
    permutations of equivalent pendant trees cannot change cycle translations.
    """
    remaining = set(g)
    degree = dict(g.degree())
    children = {i: [] for i in g}
    signatures = {}
    queue = deque(sorted(i for i in g if degree[i] < 2))
    while queue:
        i = queue.popleft()
        if i not in remaining:
            continue
        neighbours = [j for j in g[i] if j in remaining]
        signatures[i] = hashlib.sha256(
            repr(
                (
                    g.nodes[i]["species"],
                    sorted((g.edges[i, j]["mask"], signatures[j]) for j in children[i]),
                )
            ).encode()
        ).hexdigest()
        remaining.remove(i)
        if neighbours:
            parent = neighbours[0]
            children[parent].append(i)
            degree[parent] -= 1
            if degree[parent] == 1:
                queue.append(parent)
    core = g.subgraph(sorted(remaining)).copy()
    for i in core:
        core.nodes[i]["colour"] = hashlib.sha256(
            repr(
                (
                    g.nodes[i]["species"],
                    g.nodes[i]["colour"],
                    sorted((g.edges[i, j]["mask"], signatures[j]) for j in children[i]),
                )
            ).encode()
        ).hexdigest()
    return core, children, signatures


def compare_graphs_pruned(a, b, max_mappings=128):
    """Search on decorated 2-cores; certify the unchanged full periodic graphs."""
    if len(a) != len(b) or a.number_of_edges() != b.number_of_edges():
        return dict(status="different_quotient", match=False, search="pendant_core")
    ca, ta, sa = pendant_core(a)
    cb, tb, sb = pendant_core(b)
    if not ca or not cb:
        return dict(
            status="rank_deficient_quotient", match=False, search="pendant_core"
        )
    matcher = nx.algorithms.isomorphism.GraphMatcher(
        ca,
        cb,
        node_match=lambda x, y: x["species"] == y["species"]
        and x["colour"] == y["colour"],
        edge_match=lambda x, y: x["mask"] == y["mask"],
    )
    n = 0
    for proposal in matcher.isomorphisms_iter():
        n += 1
        mapping = dict(proposal)
        queue = deque(sorted(proposal))
        while queue:
            i = queue.popleft()
            j = mapping[i]
            left = sorted(ta[i], key=lambda v: (a.edges[i, v]["mask"], sa[v], v))
            right = sorted(tb[j], key=lambda v: (b.edges[j, v]["mask"], sb[v], v))
            if len(left) != len(right):
                break
            if any(
                (a.edges[i, u]["mask"], sa[u]) != (b.edges[j, v]["mask"], sb[v])
                for u, v in zip(left, right)
            ):
                break
            mapping.update(zip(left, right))
            queue.extend(left)
        if (
            len(mapping) == len(a)
            and len(set(mapping.values())) == len(b)
            and all(
                a.nodes[i]["species"] == b.nodes[j]["species"]
                for i, j in mapping.items()
            )
            and all(
                b.has_edge(mapping[i], mapping[j])
                and a.edges[i, j]["mask"] == b.edges[mapping[i], mapping[j]]["mask"]
                for i, j in a.edges
            )
        ):
            proof = verify_mapping(a, b, mapping)
            if proof is not None:
                return dict(
                    status="verified",
                    match=True,
                    mappings_attempted=n,
                    proof=proof,
                    search="pendant_core",
                    core_atoms=[len(ca), len(cb)],
                )
        if n >= max_mappings:
            return dict(
                status="mapping_limit",
                match=False,
                mappings_attempted=n,
                search="pendant_core",
            )
    return dict(
        status="no_periodic_isomorphism_found",
        match=False,
        mappings_attempted=n,
        search="pendant_core",
    )


def alarm(*_):
    raise TimeoutError("periodic graph comparison time limit")


def compute(task):
    left, right, pa, pb, timeout = task[:5]
    search = task[5] if len(task) > 5 else "vf2"
    signal.signal(signal.SIGALRM, alarm)
    signal.alarm(timeout)
    start = time.monotonic()
    result = dict(left_group=left, right_group=right, policy=POLICY, search=search)
    try:
        method = {
            "vf2pp_incidence": compare_graphs_fast,
            "pendant_core": compare_graphs_pruned,
        }.get(search, compare_graphs)
        result.update(method(graph(pa), graph(pb)))
    except Exception as exc:
        result.update(
            status="timeout" if isinstance(exc, TimeoutError) else "withheld",
            match=False,
            error=str(exc)[:400],
        )
    finally:
        signal.alarm(0)
    result["seconds"] = time.monotonic() - start
    return result


def compute_complementary(task):
    """Retain any VF2++ success; otherwise try the pendant-core proposal."""
    first = compute((*task[:5], "vf2pp_incidence"))
    if first.get("match"):
        return first
    second = compute((*task[:5], "pendant_core"))
    second["attempts"] = [
        {k: v for k, v in r.items() if k != "proof"} for r in [first, second]
    ]
    second["seconds"] = first["seconds"] + second["seconds"]
    return second
