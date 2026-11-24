"""Read selected CIF members from original archives without extracting files."""

import hashlib
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path

MAX_CIF_BYTES = 64 * 1024**2


def selected_bytes(path, locators):
    """Visit each needed archive branch once, including nested ZIP/TAR members."""
    wanted = set(locators)
    branches = set()
    for locator in wanted:
        parts = locator.split("!")
        branches.update("!".join(parts[:i]) for i in range(1, len(parts)))

    def walk(stream, name):
        """Read requested members only; archive paths never become filesystem paths."""
        if name in wanted:
            data = stream.read(MAX_CIF_BYTES + 1)
            if len(data) > MAX_CIF_BYTES:
                raise ValueError("CIF exceeds parsing byte limit: " + name)
            yield name, data
        elif name in branches:
            if name.lower().endswith(".zip"):
                with tempfile.SpooledTemporaryFile(max_size=32 * 1024**2) as spool:
                    shutil.copyfileobj(stream, spool)
                    spool.seek(0)
                    with zipfile.ZipFile(spool) as archive:
                        seen = set()
                        for info in archive.infolist():
                            child = name + "!" + info.filename
                            if child not in wanted and child not in branches:
                                continue
                            if child in seen:
                                raise ValueError("Ambiguous duplicate archive member")
                            seen.add(child)
                            with archive.open(info) as member:
                                yield from walk(member, child)
            elif name.lower().endswith((".tar.gz", ".tgz", ".tar")):
                with tarfile.open(fileobj=stream, mode="r|*") as archive:
                    seen = set()
                    for info in archive:
                        child = name + "!" + info.name
                        if child not in wanted and child not in branches:
                            continue
                        if child in seen or not info.isfile():
                            raise ValueError("Ambiguous or nonregular archive member")
                        seen.add(child)
                        with archive.extractfile(info) as member:
                            yield from walk(member, child)
            else:
                raise ValueError("Unsupported structure container: " + name)

    with Path(path).open("rb") as stream:
        yield from walk(stream, Path(path).name)


def source_path(root, artifact):
    """Allow only files beneath the configured source root, including symlink checks."""
    root = Path(root).resolve()
    path = (root / artifact).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Structure path escapes configured source root")
    return path


def check_bytes(raw, reference):
    """Require exactly the structure bytes inventoried during extraction."""
    if hashlib.sha256(raw).hexdigest() != reference["sha256"]:
        raise ValueError("Structure bytes differ from interpreted reference")
