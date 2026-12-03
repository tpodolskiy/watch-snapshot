"""Stage an allowlisted static demo and give assets content-addressed filenames."""

from hashlib import sha256
from pathlib import Path
import sys

from package_viewer import ASSETS, ROOT


def stage(root: Path, destination: Path) -> None:
    sources = {}
    for asset in ASSETS:
        path = root / "web" / asset
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular tracked source: {asset}")
        sources[asset] = path.read_bytes()
    index = sources.pop("index.html").decode("utf-8")
    files = {}
    for asset, contents in sources.items():
        path = Path(asset)
        name = f"{path.stem}.{sha256(contents).hexdigest()[:16]}{path.suffix}"
        path_ref = f"./{asset}"
        expected = 2 if asset == "mark.svg" else 1
        if index.count(path_ref) != expected:
            raise ValueError(f"Expected {expected} HTML reference(s) to {asset}.")
        index = index.replace(path_ref, f"./{name}")
        files[name] = contents
    destination.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        (destination / name).write_bytes(content)
    (destination / "index.html").write_text(index, encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/stage_demo.py DESTINATION")
    stage(ROOT, Path(sys.argv[1]))
