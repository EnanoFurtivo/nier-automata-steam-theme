import os
import tempfile
import unittest

from shared.tests.helpers import FIXTURES

import build

FIXTURE = str(FIXTURES / "translations.json")


class TransformTests(unittest.TestCase):
    def setUp(self):
        self.by_name = build.load_lists(FIXTURE)

    def run_transform(self, css):
        used, unknown = set(), set()
        out = build.transform(css, self.by_name, used, unknown)
        return out, used, unknown

    def test_emits_previous_hash_fallback(self):
        out, used, _ = self.run_transform(".mainmenu_Item{}")
        self.assertIn(":is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_'])", out)
        self.assertEqual(used, {"mainmenu_Item"})

    def test_fallback_only_for_listed_names(self):
        used, unknown = set(), set()
        out = build.transform(".mainmenu_Item{}", self.by_name, used, unknown, frozenset())
        self.assertIn(".mainmenu_Item{}", out)
        self.assertNotIn("[class~=", out)
        out = build.transform(".mainmenu_Item{}", self.by_name, used, unknown, frozenset({"mainmenu_Item"}))
        self.assertIn(":is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_'])", out)

    def test_aliases_emitted_next_to_name(self):
        used, unknown = set(), set()
        aliases = {"mainmenu_Item": ("K8qCeOKfwRI-",), "solo_Thing": ("a1-", "b2-")}
        out = build.transform(".mainmenu_Item{}.solo_Thing{}", self.by_name, used, unknown,
                              frozenset({"mainmenu_Item"}), aliases)
        self.assertIn(":is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_'],.K8qCeOKfwRI-)", out)
        self.assertIn(":is(.solo_Thing,.a1-,.b2-)", out)
        out = build.transform(".mainmenu_Item{}", self.by_name, used, unknown, frozenset(),
                              aliases)
        self.assertIn(":is(.mainmenu_Item,.K8qCeOKfwRI-){}", out)

    def test_load_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "aliases.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# comment\nmainmenu_Item K8qCeOKfwRI-  # beta\n\nlonely\n"
                         "a_B x- y-\na_B z-\n")
            self.assertEqual(build.load_aliases(path),
                             {"mainmenu_Item": ("K8qCeOKfwRI-",), "a_B": ("x-", "y-", "z-")})
            self.assertEqual(build.load_aliases(os.path.join(tmp, "missing.txt")), {})

    def test_no_fallback_when_single_value(self):
        out, used, _ = self.run_transform(".solo_Thing{}")
        self.assertIn(".solo_Thing{}", out)
        self.assertNotIn(":is(", out)
        self.assertEqual(used, {"solo_Thing"})

    def test_declarations_untouched(self):
        out, _, _ = self.run_transform("a{background:url(x.mainmenu_Item.png);transition:.5s}")
        self.assertIn("background:url(x.mainmenu_Item.png);transition:.5s", out)

    def test_at_rules_untouched(self):
        css = "@media (min-width:.mainmenu_Item){a{color:red}}\n@keyframes .mainmenu_Item{from{opacity:0}}"
        out, used, _ = self.run_transform(css)
        self.assertIn("@media (min-width:.mainmenu_Item){", out)
        self.assertIn("@keyframes .mainmenu_Item{", out)
        self.assertNotIn(":is(", out)
        self.assertEqual(used, set())

    def test_comments_stripped(self):
        out, _, _ = self.run_transform("/* hi .mainmenu_Item */a{color:red}")
        self.assertNotIn("hi", out)
        self.assertNotIn("/*", out)

    def test_unknown_steamlike_name_reported(self):
        _, _, unknown = self.run_transform(".foo_Bar{}\n.Panel{}")
        self.assertEqual(unknown, {"foo_Bar"})


class PreviousHashTests(unittest.TestCase):
    def test_previous_hash_rejects_friendly_and_readable_forms(self):
        latest = "_3TbvLZfoYI3lK7T5Ry3D1y"
        self.assertIsNone(build.previous_hash(["u", "mainmenu_Item", latest]))
        self.assertIsNone(build.previous_hash(["u", "mainmenu_Item_2w9Tp", latest]))

    def test_previous_hash_accepts_real_hash(self):
        vals = ["u", "_2w9TpQwxU7vcwaAbf3KGv_", "_3TbvLZfoYI3lK7T5Ry3D1y"]
        self.assertEqual(build.previous_hash(vals), "_2w9TpQwxU7vcwaAbf3KGv_")


class BuildTests(unittest.TestCase):
    def test_build_writes_header_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = os.path.join(tmp, "src"), os.path.join(tmp, "out")
            os.makedirs(os.path.join(src, "sub"))
            with open(os.path.join(src, "sub", "a.css"), "w", encoding="utf-8") as fh:
                fh.write(".mainmenu_Item{color:red}.foo_Bar{}")
            result = build.build(src, out, FIXTURE, prev_for=None)
            with open(os.path.join(out, "sub", "a.css"), encoding="utf-8") as fh:
                text = fh.read()
        self.assertEqual((result.files, result.used, result.unknown), (1, {"mainmenu_Item"}, {"foo_Bar"}))
        self.assertTrue(text.startswith("/* NieR-Automata theme"))
        self.assertIn(":is(.mainmenu_Item,", text)


if __name__ == "__main__":
    unittest.main()
