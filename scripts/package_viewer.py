#!/usr/bin/env python3
"""Package only reviewed viewer assets. Never walk a user data directory."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ASSETS = ("index.html", "mark.svg", "styles.css", "snapshot.js", "app.js")
VERSION = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", re.ASCII)
ROOT = Path(__file__).resolve().parents[1]
OFFLINE = b"""# Watch Snapshot viewer

The demo data is synthetic. This bundle contains only the viewer and license.
For maximal browser compatibility, extract the archive and run:

    python3 -m http.server 8000 --bind 127.0.0.1

Open http://127.0.0.1:8000/ and choose your own snapshot file if desired.
Do not place a real snapshot or key in the directory you serve.
Keep private outputs outside the extracted folder and any web root.
"""


def build(root: Path, output: Path, version: str) -> tuple[Path, Path]:
    if not VERSION.fullmatch(version):
        raise ValueError("Expected a version such as v0.2.0.")
    sources = [(asset, root / "web" / asset) for asset in ASSETS]
    sources.append(("LICENSE", root / "LICENSE"))
    contents = {}
    for name, path in sources:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular tracked source: {name}")
        contents[name] = path.read_bytes()
    contents["README-OFFLINE.md"] = OFFLINE
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"watch-snapshot-viewer-{version}.zip"
    with ZipFile(archive, "w", allowZip64=False) as z:
        for name, payload in sorted(contents.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, payload, compress_type=ZIP_DEFLATED, compresslevel=9)
    checksums = output / "SHA256SUMS"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksums.write_text(f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
    return archive, checksums


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        print("\n".join(str(p) for p in build(ROOT, args.out, args.version)))
    except ValueError as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
