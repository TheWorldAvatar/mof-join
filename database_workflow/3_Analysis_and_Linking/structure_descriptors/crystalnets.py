"""Calculate method-specific periodic-net signatures with a persistent Julia worker."""

import json
import os
import selectors
import subprocess
import tempfile
import time
from pathlib import Path

from linking.network import identity

from structure_descriptors.process import environment, stop

CLUSTERINGS = ("SingleNodes", "AllNodes", "Standard", "PE")


def signatures(result):
    """Require all periodic components for each clustering; retain multiplicity."""
    output = {}
    count = result.get("components", 0)
    if result.get("status") != "completed" or not isinstance(count, int) or count < 1:
        return output
    for method in CLUSTERINGS:
        rows = [r for r in result.get("results", []) if r["clustering"] == method]
        if len(rows) != count or {r["component"] for r in rows} != set(
            range(1, count + 1)
        ):
            continue
        if any(
            r.get("error") or r.get("dimension") not in (1, 2, 3) or not r.get("genome")
            for r in rows
        ):
            continue
        output[method] = identity(sorted((r["dimension"], r["genome"]) for r in rows))
    return output


class Worker:
    """Restart after a timeout; keep Julia compilation outside normal task timing."""

    def __init__(self, config):
        """Delay process creation until the first uncached structure."""
        self.config = config
        self.process = None
        self.log = None
        self.pending = b""
        self.first = True
        self.versions = {}

    def close(self):
        """Stop the worker and all descendants, including after Python errors."""
        if self.process is not None:
            stop(self.process)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None
        if self.log is not None:
            self.log.close()
            self.log = None

    def receive(self, prefix, timeout):
        """Read bounded protocol lines using a real wall-clock deadline."""
        deadline = time.monotonic() + timeout
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while True:
                while b"\n" in self.pending:
                    line, self.pending = self.pending.split(b"\n", 1)
                    if line.startswith(prefix):
                        return json.loads(line[len(prefix) :])
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise TimeoutError("CrystalNets worker timed out")
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError("CrystalNets worker exited before responding")
                self.pending += chunk
                if len(self.pending) > 8_000_000:
                    raise ValueError("CrystalNets response exceeds output limit")

    def start(self):
        """Load the pinned project once; use one Julia and one BLAS thread."""
        env = environment()
        env["JULIA_NUM_THREADS"] = "1"
        if self.config.get("depot"):
            env["JULIA_DEPOT_PATH"] = self.config["depot"]
        self.log = tempfile.TemporaryFile()
        self.pending, self.first = b"", True
        self.process = subprocess.Popen(
            [
                self.config["executable"],
                "--startup-file=no",
                "--threads=1",
                "--project=" + self.config["project"],
                str(Path(__file__).with_name("crystalnets_worker.jl")),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.log,
            env=env,
            start_new_session=True,
        )
        self.versions = self.receive(b"@READY\t", self.config["startup_seconds"])

    def compute(self, cif, request_id):
        """Return a topology result, retaining failures as unresolved evidence."""
        try:
            if self.process is None:
                self.start()
            self.process.stdin.write(
                (json.dumps(dict(path=str(cif), id=request_id)) + "\n").encode()
            )
            self.process.stdin.flush()
            limit = self.config["startup_seconds" if self.first else "timeout_seconds"]
            result = self.receive(b"@RESULT\t", limit)
            if result.pop("id") != request_id:
                raise ValueError("CrystalNets response does not match request")
            self.first = False
            result["signatures"] = signatures(result)
            result["versions"] = self.versions
            return result
        except (OSError, RuntimeError, ValueError, TimeoutError, KeyError) as error:
            diagnostics = ""
            if self.log is not None:
                self.log.seek(0)
                diagnostics = self.log.read(8000).decode(errors="replace")
            self.close()
            return dict(
                status="timeout" if isinstance(error, TimeoutError) else "error",
                error=str(error),
                diagnostics=diagnostics,
                signatures={},
            )
