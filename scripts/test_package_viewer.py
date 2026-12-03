from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import unittest
from zipfile import ZipFile

from package_viewer import ASSETS, build


class PackagingTests(unittest.TestCase):
    def test_only_allowlisted_files_and_reproducible_output(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            (root / "web").mkdir()
            for name in ASSETS:
                (root / "web" / name).write_text(f"synthetic: {name}", encoding="utf-8")
            (root / "web" / "personal-snapshot.json").write_text("not a viewer asset", encoding="utf-8")
            (root / "LICENSE").write_text("synthetic example license", encoding="utf-8")
            a, checksum = build(root, root / "one", "v0.2.0")
            b, _ = build(root, root / "two", "v0.2.0")
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(checksum.read_text(), f"{hashlib.sha256(a.read_bytes()).hexdigest()}  {a.name}\n")
            with ZipFile(a) as zipf:
                self.assertEqual(set(zipf.namelist()), {*ASSETS, "LICENSE", "README-OFFLINE.md"})
                self.assertIsNone(zipf.testzip())

    def test_invalid_version_never_writes(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            for invalid in ("../v0.2.0", "v01.2.0", "v1.2.3+metadata", "v1.2.3\n", "1.2.3"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    build(root, root / "out", invalid)
            self.assertFalse((root / "out").exists())

    def test_packaging_refuses_symlinked_source(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            (root / "web").mkdir()
            (root / "outside").write_text("not viewer content", encoding="utf-8")
            (root / "web" / ASSETS[0]).symlink_to(root / "outside")
            with self.assertRaises(ValueError):
                build(root, root / "out", "v0.2.0")


if __name__ == "__main__":
    unittest.main()
