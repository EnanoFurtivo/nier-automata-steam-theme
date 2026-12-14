""".github/CODEOWNERS follows shared/dev/area_check.py: every pattern falls in the area its
"# area:" comment names, and every area folder has its own pattern. Plain text parsing."""
import re
import unittest

from shared.tests.helpers import REPO

import area_check

CODEOWNERS = REPO / ".github" / "CODEOWNERS"


def entries():
    """(area, pattern, owners) for every rule, the area taken from the last "# area:" comment."""
    area, out = None, []
    for line in CODEOWNERS.read_text(encoding="utf-8").splitlines():
        m = re.match(r"#\s*area:\s*([\w-]+)", line.strip())
        if m:
            area = m.group(1)
        elif line.strip() and not line.lstrip().startswith("#"):
            pattern, *owners = line.split()
            out.append((area, pattern, owners))
    return out


def sample(pattern):
    """A repo path the pattern matches: a file inside a folder pattern, the file itself, or
    for `*` a root file outside every area folder."""
    if pattern == "*":
        return "a-new-root-file"
    path = pattern.lstrip("/")
    return path + "x" if path.endswith("/") else path


class CodeownersTests(unittest.TestCase):
    def test_every_pattern_is_in_its_area(self):
        rules = entries()
        self.assertTrue(rules)
        for area, pattern, owners in rules:
            self.assertIn(area, area_check.AREAS, f"{pattern}: unknown area {area!r}")
            self.assertEqual(area_check.owner(sample(pattern)), area, pattern)
            self.assertTrue(owners and all(o.startswith("@") for o in owners), pattern)

    def test_every_area_folder_has_a_pattern(self):
        patterns = {pattern for _, pattern, _ in entries()}
        folders = list(area_check.FOLDERS.values()) + [
            f for fs in area_check.SUBAREAS.values() for f in fs]
        for folder in folders + ["shared"]:
            self.assertIn(f"/{folder}/", patterns, folder)
        self.assertIn("*", patterns)  # everything else belongs to shared

    def test_patterns_are_ordered_general_first(self):
        """The last match wins: a folder's pattern must come after its parent folder's."""
        order = [pattern for _, pattern, _ in entries()]
        self.assertEqual(order[0], "*")
        for i, pattern in enumerate(order):
            for parent in order[i + 1:]:
                if parent != "*" and parent.endswith("/") and pattern.startswith(parent):
                    self.fail(f"{parent} comes after {pattern}, which it contains")


if __name__ == "__main__":
    unittest.main()
