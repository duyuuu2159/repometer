"""Build a reproducible, dependency-free Python zipapp from the source checkout."""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def build(dest: Path) -> None:
    if dest.suffix != ".pyz":
        raise ValueError("expected an output path ending in .pyz")
    dest.parent.mkdir(parents=True, exist_ok=True)
    files = {
        "__main__.py": b"from repometer.cli import main\nraise SystemExit(main())\n",
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    for source in sorted((ROOT / "src" / "repometer").glob("*.py")):
        files[f"repometer/{source.name}"] = source.read_bytes()
    with tempfile.TemporaryDirectory(dir=dest.parent) as temporary:
        path = Path(temporary) / "repometer.pyz"
        with ZipFile(path, mode="x") as archive:
            for name, content in sorted(files.items()):
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, content.replace(b"\r\n", b"\n"))
        os.replace(path, dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", nargs="?", type=Path, default=ROOT / "dist" / "repometer.pyz")
    args = parser.parse_args()
    build(args.dest)
    print(args.dest)
