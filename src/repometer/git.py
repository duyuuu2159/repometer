"""Read logical file sizes from Git; never open files in the working tree."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Iterable


class RepositoryError(Exception):
    """Measurement failed; no partial result should be used to pass a budget."""


@dataclass(frozen=True)
class Snapshot:
    files: dict[str, int]
    excluded: int = 0
    symlinks: int = 0
    submodules: int = 0


@dataclass
class _Tree:
    blobs: dict[str, bytes]
    excluded: int = 0
    symlinks: int = 0
    submodules: int = 0

    def measure(self, sizes: dict[bytes, int]) -> Snapshot:
        return Snapshot(
            {path: sizes[oid] for path, oid in self.blobs.items()},
            self.excluded,
            self.symlinks,
            self.submodules,
        )


def _git(root: Path, *args: str, data: bytes = b"") -> bytes:
    env = os.environ.copy()
    # Keep GIT_INDEX_FILE: hooks may intentionally use an alternate index.
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "--no-pager", *args],
            cwd=root,
            env=env,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as exc:
        raise RepositoryError(f"cannot run Git in {root}: {exc}") from exc
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip() or "Git returned no details"
        raise RepositoryError(f"git {args[0]} failed: {reason}")
    return result.stdout


def _tree(root: Path, revision: str | None, excludes: tuple[str, ...]) -> _Tree:
    if revision is None:
        # :/ makes invocation from a subdirectory equivalent to invocation at the root.
        listing = _git(root, "ls-files", "--full-name", "--stage", "-z", "--", ":/")
    else:
        if not revision or revision.startswith("-") or "\x00" in revision:
            raise RepositoryError("expected a nonempty Git revision, not an option")
        tree = _git(
            root, "rev-parse", "--verify", "--end-of-options", revision + "^{tree}"
        ).strip()
        listing = _git(root, "ls-tree", "-rz", "--full-tree", tree.decode("ascii"))
    result = _Tree({})
    for record in listing.split(b"\0"):
        if not record:
            continue
        header, sep, raw_name = record.partition(b"\t")
        fields = header.split()
        if not sep or not raw_name or len(fields) != 3:
            raise RepositoryError("malformed Git listing")
        name = raw_name.decode("utf-8", "surrogateescape")
        if revision is None:
            mode, oid, stage = fields
            if stage != b"0":
                raise RepositoryError(f"resolve the merge conflict at {name!r} first")
        else:
            mode, _, oid = fields
        if any(fnmatchcase(name, pat) for pat in excludes):
            result.excluded += 1
        elif mode == b"120000":
            result.symlinks += 1
        elif mode == b"160000":
            result.submodules += 1
        elif mode in (b"100644", b"100755"):
            result.blobs[name] = oid
        else:
            raise RepositoryError(f"unexpected file mode {mode!r} for {name!r}")
    return result


def _sizes(root: Path, oids: set[bytes]) -> dict[bytes, int]:
    if not oids:
        return {}
    # Batch all unique object IDs for both snapshots in one process.
    requests = sorted(oids)
    result = _git(
        root, "cat-file", "--batch-check", data=b"\n".join(requests) + b"\n"
    ).splitlines()
    if len(result) != len(requests):
        raise RepositoryError("Git returned an incomplete object-size inventory")
    sizes = {}
    for oid, record in zip(requests, result):
        fields = record.split()
        if len(fields) != 3 or fields[0] != oid or fields[1] != b"blob" or not fields[2].isdigit():
            raise RepositoryError(
                f"cannot read a local blob for {oid!r}; check the repository or fetch missing objects"
            )
        sizes[oid] = int(fields[2])
    return sizes


def read_snapshots(
    root: Path | str = ".",
    *,
    source: str | None = None,
    against: str | None = None,
    exclude: Iterable[str] = (),
) -> tuple[Snapshot, Snapshot | None]:
    """Read regular files in the index (or source tree) and an optional base tree."""
    path = Path(root)
    patterns = tuple(exclude)
    current = _tree(path, source, patterns)
    base = _tree(path, against, patterns) if against is not None else None
    unique = set(current.blobs.values())
    if base is not None:
        unique.update(base.blobs.values())
    sizes = _sizes(path, unique)
    return current.measure(sizes), base.measure(sizes) if base is not None else None
