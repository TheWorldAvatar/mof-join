"""Bound parallel work; choose stable ordering or immediate completion delivery."""

import multiprocessing
import os
from collections import deque
from concurrent.futures import (
    FIRST_COMPLETED,
    ProcessPoolExecutor,
    ThreadPoolExecutor,
    wait,
)


def single_thread():
    """Prevent each process from starting a second pool of numerical threads."""
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    try:
        from threadpoolctl import threadpool_limits

        threadpool_limits(1)
    except ImportError:
        pass


def ordered_map(function, jobs, workers=1, threads=False):
    """Keep at most twice the worker count in flight; propagate task failures."""
    if not 1 <= workers <= 24:
        raise ValueError("Use 1–24 workers")
    if workers == 1:
        for job in jobs:
            yield function(job)
        return
    executor = ThreadPoolExecutor if threads else ProcessPoolExecutor
    options = (
        {}
        if threads
        else {
            "initializer": single_thread,
            "mp_context": multiprocessing.get_context("spawn"),
        }
    )
    with executor(max_workers=workers, **options) as pool:
        pending = deque()
        try:
            for job in jobs:
                pending.append(pool.submit(function, job))
                if len(pending) >= 2 * workers:
                    yield pending.popleft().result()
            while pending:
                yield pending.popleft().result()
        finally:
            for future in pending:
                future.cancel()


def completed_map(function, jobs, workers=1):
    """Refill bounded comparison jobs as they finish, independent of slow siblings."""
    if not 1 <= workers <= 24:
        raise ValueError("Use 1–24 workers")
    if workers == 1:
        yield from map(function, jobs)
        return
    jobs = iter(jobs)
    with ProcessPoolExecutor(
        max_workers=workers,
        initializer=single_thread,
        mp_context=multiprocessing.get_context("spawn"),
    ) as pool:
        pending = set()
        exhausted = False
        try:
            while pending or not exhausted:
                while len(pending) < 2 * workers and not exhausted:
                    try:
                        pending.add(pool.submit(function, next(jobs)))
                    except StopIteration:
                        exhausted = True
                if not pending:
                    break
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    yield future.result()
        finally:
            for future in pending:
                future.cancel()
