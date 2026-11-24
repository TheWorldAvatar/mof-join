"""Bound external calculations and stop their entire process group on timeout."""

import os
import signal
import subprocess


def stop(process):
    """Reap a process and kill any children still in its private process group."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def environment():
    """Limit scientific libraries to one thread per external worker."""
    env = os.environ.copy()
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        env[key] = "1"
    return env


def execute(command, directory, timeout):
    """Run with file-backed logs; return bounded diagnostics and exit status."""
    with (directory / "stdout").open("wb") as out:
        with (directory / "stderr").open("wb") as err:
            process = subprocess.Popen(
                command,
                stdout=out,
                stderr=err,
                start_new_session=True,
                env=environment(),
                cwd=directory,
            )
            try:
                code = process.wait(timeout=timeout)
                status = "completed" if code == 0 else "error"
            except subprocess.TimeoutExpired:
                status, code = "timeout", None
            finally:
                stop(process)
    # Oversized stdout cannot be parsed as a complete decomposition.
    path = directory / "stdout"
    truncated = path.stat().st_size > 1_000_000
    with path.open("rb") as stream:
        stdout = stream.read(1_000_000).decode(errors="replace")
    with (directory / "stderr").open("rb") as stream:
        stderr = stream.read(8000).decode(errors="replace")
    return dict(
        status="output_limit" if truncated else status,
        returncode=code,
        stdout=stdout,
        stderr=stderr,
    )
