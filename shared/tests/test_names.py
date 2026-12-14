"""Offline tests of dev/tools/names.py (no Steam needed)."""
import subprocess
import sys
import unittest

from tests.helpers import THEME, require_translations
from dev.tools import names


class SelectorTest(unittest.TestCase):
    def setUp(self):
        require_translations(self)

    def test_unknown_friendly_name_raises(self):
        with self.assertRaises(KeyError) as ctx:
            names.selector(".gamepadhome_NoExisteEstaClase")
        self.assertIn("gamepadhome_NoExisteEstaClase", str(ctx.exception))

    def test_plain_class_is_left_alone(self):
        self.assertEqual(names.selector(".gpfocus"), ".gpfocus")

    def test_known_name_becomes_is_selector(self):
        name = next(n for n in names._lists() if n.startswith("gamepadhome_"))
        self.assertTrue(names.selector("." + name).startswith(":is(."))


class ImportTest(unittest.TestCase):
    def test_module_imports_without_helpers(self):
        r = subprocess.run([sys.executable, "-c", "import dev.tools.names"],
                           cwd=THEME, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
