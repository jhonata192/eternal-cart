"""The distributable PC bundle must contain Prism and its native bridge."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from verify_prism_bundle import main, prism_payload  # noqa: E402


class PrismBundleGateTest(unittest.TestCase):
    def test_complete_prism_payload_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "eternal-cart" / "_internal"
            package = root / "prism"
            native = package / "_native"
            native.mkdir(parents=True)
            (package / "__init__.py").write_text("", encoding="utf-8")
            (native / "_prism_cffi.pyd").write_bytes(b"bridge")
            self.assertEqual(prism_payload(root), (True, True))
            self.assertEqual(main([str(root)]), 0)

    def test_missing_package_or_native_bridge_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "prism"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            self.assertEqual(prism_payload(root), (True, False))
            self.assertEqual(main([str(root)]), 1)


if __name__ == "__main__":
    unittest.main()
