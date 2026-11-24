"""Measure a command's elapsed time, CPU use and aggregate process-tree memory."""

import argparse
import json
import os
import resource
import shutil
import signal
import subprocess
import time
from pathlib import Path


def memory(pid):
    """Return process PSS/RSS and parent IDs without reading command arguments."""
    processes = {}
    for item in Path("/proc").iterdir():
        if not item.name.isdigit():
            continue
        try:
            stat = (item / "stat").read_text().rsplit(")", 1)[1].split()
            processes[int(item.name)] = int(stat[1])
        except (OSError, ValueError, IndexError):
            continue
    selected = {pid}
    while True:
        children = {p for p, parent in processes.items() if parent in selected}
        if children <= selected:
            break
        selected.update(children)
    totals = {"Rss": 0, "Pss": 0}
    for child in selected:
        try:
            for line in Path(f"/proc/{child}/smaps_rollup").read_text().splitlines():
                key, _, value = line.partition(":")
                if key in totals:
                    totals[key] += int(value.split()[0]) * 1024
        except (OSError, ValueError, IndexError):
            continue
    return dict(processes=len(selected), **totals)


def main():
    """Wrap a command, sample total memory every second and preserve its exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-free-gib", type=float, default=20)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or args.output.exists():
        parser.error("Supply a command and new measurement output")
    started = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    peak = {"Rss": 0, "Pss": 0, "processes": 0}
    env = dict(
        os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1"
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    history = args.output.with_suffix(".resources.jsonl")
    if history.exists():
        parser.error("Choose a new resource-history file")
    process = subprocess.Popen(command, env=env, start_new_session=True)
    stopped_reason = None
    with history.open("x") as stream:
        while process.poll() is None:
            current = memory(process.pid)
            peak = {key: max(value, current[key]) for key, value in peak.items()}
            free = shutil.disk_usage(args.output.parent).free
            stream.write(
                json.dumps(
                    dict(
                        unix_time=time.time(),
                        elapsed_seconds=time.monotonic() - started,
                        disk_free_bytes=free,
                        **current,
                    )
                )
                + "\n"
            )
            stream.flush()
            if free < args.min_free_gib * 1024**3:
                stopped_reason = "Disk headroom below configured reserve"
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                break
            time.sleep(5)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    result = dict(
        exit_code=process.returncode,
        elapsed_seconds=time.monotonic() - started,
        cpu_seconds=after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
        peak_memory_bytes=peak,
        memory_measurement=(
            "5-second Linux process-tree samples; PSS apportions shared pages"
        ),
        stopped_reason=stopped_reason,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    raise SystemExit(process.returncode)


if __name__ == "__main__":
    main()
