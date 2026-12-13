import json
import unittest

from tests.helpers import THEME

BUILTIN_TABS = {"bigpicture", "QuickAccess", "MainMenu", "notificationtoasts", "bigpictureoverlay"}


def load_manifest():
    with open(THEME / "theme.json", encoding="utf-8") as fh:
        return json.load(fh)


def patch_file_maps(manifest):
    """Yield (label, {file: [tabs]}) for every option value and component."""
    for name, patch in manifest.get("patches", {}).items():
        for value, files in patch.get("values", {}).items():
            yield f"{name}={value}", files
    for name, comp in manifest.get("components", {}).items():
        for value, files in comp.get("values", {}).items():
            yield f"{name}={value}", files


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = load_manifest()

    def test_valid_json_and_manifest_9(self):
        self.assertEqual(self.manifest["manifest_version"], 9)

    def test_inject_files_exist(self):
        for rel in self.manifest["inject"]:
            self.assertTrue((THEME / rel).is_file(), rel)

    def test_patch_files_exist(self):
        for label, files in patch_file_maps(self.manifest):
            for rel in files:
                self.assertTrue((THEME / rel).is_file(), f"{label}: {rel}")

    def test_tabs_valid(self):
        valid = BUILTIN_TABS | set(self.manifest.get("tabs", {}))
        used = [(rel, tabs) for rel, tabs in self.manifest["inject"].items()]
        for label, files in patch_file_maps(self.manifest):
            used.extend((f"{label}: {rel}", tabs) for rel, tabs in files.items())
        for where, tabs in used:
            for tab in tabs:
                self.assertIn(tab, valid, where)

    def test_defaults_in_values(self):
        for name, patch in self.manifest.get("patches", {}).items():
            self.assertIn(patch["default"], patch["values"], name)

    def test_checkbox_values_yes_no(self):
        for name, patch in self.manifest.get("patches", {}).items():
            if patch.get("type") == "checkbox":
                self.assertEqual(set(patch["values"]), {"Yes", "No"}, name)

    def test_scanlines_dropdown(self):
        patch = self.manifest["patches"]["Scanlines"]
        self.assertEqual(patch["type"], "dropdown")
        self.assertEqual(list(patch["values"]), ["No", "Suaves", "Marcadas"])
        self.assertEqual(patch["default"], "Marcadas")

    def test_art_dropdown(self):
        patches = self.manifest["patches"]
        self.assertNotIn("Carátulas en sepia", patches)
        patch = patches["Carátulas"]
        self.assertEqual(patch["type"], "dropdown")
        self.assertEqual(list(patch["values"]), ["Color original", "Sepia", "Paleta NieR"])
        self.assertEqual(patch["default"], "Paleta NieR")
        self.assertEqual(patch["values"]["Color original"], {})


if __name__ == "__main__":
    unittest.main()
