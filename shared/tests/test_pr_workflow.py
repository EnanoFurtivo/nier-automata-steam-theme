""".github/workflows/pr.yml: it runs on pull requests to main, to the area branches combine.yml
merges and to the beta branches beta.yml syncs, and stays read-only. Plain text parsing, no YAML
library."""
import re
import unittest

from shared.tests.helpers import REPO

import area_check

WORKFLOWS = REPO / ".github" / "workflows"


def read(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def code(text):
    """The workflow without its full-line comments."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def flow_lists(text, key):
    """Every flow list `key: [a, b, ...]` of a workflow (on one line or several), as lists."""
    return [[item.strip().strip("'\"") for item in m.group(1).split(",") if item.strip()]
            for m in re.finditer(rf"^\s*{key}:\s*\[([^\]]*)\]", code(text), re.M)]


class BranchListTests(unittest.TestCase):
    def setUp(self):
        self.combine, self.beta, self.pr = read("combine.yml"), read("beta.yml"), read("pr.yml")

    def test_combine_lists_its_areas_twice_the_same(self):
        push, = flow_lists(self.combine, "branches")
        dispatch, = flow_lists(self.combine, "options")
        self.assertEqual(sorted(push), sorted(dispatch))
        self.assertEqual(len(push), len(set(push)))

    def pr_branches(self):
        """pr.yml's on.pull_request.branches: (main?, area branches, beta branches)."""
        branches, = flow_lists(self.pr, "branches")
        self.assertEqual(len(branches), len(set(branches)))
        beta = [b for b in branches if b.startswith("beta-")]
        areas = [b for b in branches if b != "main" and b not in beta]
        return "main" in branches, areas, beta

    def test_pr_runs_on_main(self):
        self.assertTrue(self.pr_branches()[0], "pr.yml must run on pull requests to main")

    def test_pr_area_branches_are_combine_areas(self):
        push, = flow_lists(self.combine, "branches")
        self.assertEqual(sorted(self.pr_branches()[1]), sorted(push),
                         "pr.yml must list the area branches combine.yml merges")

    def test_pr_beta_branches_are_beta_sync_matrix(self):
        matrix, = flow_lists(self.beta, "branch")
        self.assertEqual(sorted(self.pr_branches()[2]), sorted(matrix))

    def test_lists_match_area_check(self):
        """The workflows and shared/dev/area_check.py know the same branches."""
        _, areas, beta = self.pr_branches()
        self.assertEqual(set(areas), set(area_check.AREAS) - set(area_check.BETA))
        self.assertEqual(set(beta), set(area_check.BETA))

    def test_same_python_as_combine(self):
        version = re.compile(r"python-version:\s*\"?([0-9.]+)")
        self.assertEqual(set(version.findall(self.pr)), set(version.findall(self.combine)))


class ReadOnlyTests(unittest.TestCase):
    """Pull requests come from forks: their code must never get a write token or secrets."""

    def test_pull_request_event_read_only(self):
        pr = code(read("pr.yml"))
        self.assertRegex(pr, r"(?m)^on:\s*\n\s+pull_request:\s*$")
        self.assertNotIn("pull_request_target", pr)
        self.assertRegex(pr, r"(?m)^permissions:\s*\n\s+contents: read\s*$")
        self.assertNotRegex(pr, r"(?m)^\s*[\w-]+:\s*write\s*$")  # no write permission anywhere
        for forbidden in ("secrets.", "git push", "persist-credentials: true"):
            self.assertNotIn(forbidden, pr)
        checkouts = pr.count("actions/checkout@")
        self.assertEqual(pr.count("persist-credentials: false"), checkouts)


if __name__ == "__main__":
    unittest.main()
