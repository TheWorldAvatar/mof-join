"""Try a short graph search, certify full networks, then fall back when needed."""

import signal
import time

import numpy as np

from geometry.periodic_graph import (
    compare_graphs_fast,
    compare_graphs_pruned,
    graph,
)

STRATEGY = "certified-pendant-search-with-vf2pp-fallback-v1"
FAST_SECONDS = 0.2


def bounded(seconds, function):
    """Run a single deadline without silently cancelling an enclosing timer."""

    def expired(*_):
        raise TimeoutError("phase time budget exceeded")

    handler = signal.signal(signal.SIGALRM, expired)
    previous = signal.setitimer(signal.ITIMER_REAL, max(seconds, 1e-6))
    if previous[0]:
        signal.setitimer(signal.ITIMER_REAL, *previous)
        signal.signal(signal.SIGALRM, handler)
        raise RuntimeError("Nested graph deadlines are forbidden")
    try:
        return function()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)


def require(condition):
    """Reject an invalid certificate even when Python assertions are disabled."""
    if not condition:
        raise ValueError("Invalid full periodic-network certificate")


def check_certificate(left, right, result):
    """Check every atom, labelled bond, lattice equation and periodic dimension."""
    proof = result["proof"]
    nodes, targets = sorted(left), proof["mapping"]
    require(len(nodes) == len(right) == len(targets))
    require(set(targets) == set(right))
    mapping = dict(zip(nodes, targets))
    basis = np.asarray(proof["basis"])
    offsets = np.asarray(proof["cell_shifts"])
    require(basis.shape == (3, 3) and offsets.shape == (len(left), 3))
    require(np.array_equal(basis, np.rint(basis)))
    require(np.array_equal(offsets, np.rint(offsets)))
    basis, offsets = basis.astype(np.int64), offsets.astype(np.int64)
    shifts = dict(zip(nodes, offsets))
    a, b, c = basis
    determinant = int(
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    require(abs(determinant) == 1 and proof["determinant"] == determinant)
    require(
        left.number_of_edges() == right.number_of_edges() == proof["edges_verified"]
    )
    for node, target in mapping.items():
        require(left.nodes[node]["species"] == right.nodes[target]["species"])
    for i, j, edge in left.edges(data=True):
        m, n = mapping[i], mapping[j]
        require(right.has_edge(m, n) and edge["mask"] == right.edges[m, n]["mask"])
        source_shift = np.asarray(edge["shift"], dtype=np.int64) * (1 if i < j else -1)
        target_shift = np.asarray(right.edges[m, n]["shift"], dtype=np.int64)
        target_shift = target_shift * (1 if m < n else -1)
        require(
            np.array_equal(target_shift, source_shift @ basis + shifts[j] - shifts[i])
        )
    root = nodes[0]
    paths, queue = {root: np.zeros(3, dtype=np.int64)}, [root]
    for i in queue:
        for j in left[i]:
            if j not in paths:
                offset = np.asarray(left.edges[i, j]["shift"]) * (1 if i < j else -1)
                paths[j] = paths[i] + offset
                queue.append(j)
    require(len(paths) == len(left))
    cycles = [
        paths[i] + np.asarray(edge["shift"]) * (1 if i < j else -1) - paths[j]
        for i, j, edge in left.edges(data=True)
    ]
    require(np.linalg.matrix_rank(np.asarray(cycles, dtype=float)) == 3)
    return True


def compare_payload_graphs(left, right, seconds):
    """Accept certified fast matches; preserve the original fallback allowance.

    Graph construction consumes the original phase budget. The optional search
    gets an additional 0.2 seconds, so it cannot shorten the fallback search.
    Failed fast attempts never establish a negative relationship.
    """
    trace = dict(attempted=False, fallback=False, search_budget_seconds=FAST_SECONDS)

    def finish(result):
        return dict(result, search_strategy=STRATEGY, fast_path=dict(trace))

    def failure(error):
        return finish(
            dict(
                status="timeout" if isinstance(error, TimeoutError) else "withheld",
                error=str(error)[:300],
            )
        )

    started = time.monotonic()
    try:
        a, b = bounded(seconds, lambda: (graph(left), graph(right)))
        remaining = seconds - (time.monotonic() - started)
        if remaining <= 0:
            raise TimeoutError("phase time budget exceeded")
    except Exception as error:
        return failure(error)
    trace["fallback_budget_seconds"] = remaining
    if len(a) == len(b) and a.number_of_edges() == b.number_of_edges():
        trace["attempted"] = True
        begin = time.monotonic()
        try:
            result = bounded(FAST_SECONDS, lambda: compare_graphs_pruned(a, b))
            trace["status"] = result["status"]
            if result.get("match"):
                check_certificate(a, b, result)
                trace["certified_match"] = True
                trace["elapsed_seconds"] = time.monotonic() - begin
                return finish(result)
        except Exception as error:
            trace["status"] = type(error).__name__
            trace["error"] = str(error)[:300]
        trace["elapsed_seconds"] = time.monotonic() - begin
    trace["fallback"] = True
    try:
        return finish(bounded(remaining, lambda: compare_graphs_fast(a, b)))
    except Exception as error:
        return failure(error)
