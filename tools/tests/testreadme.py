"""Fact discipline for the documentation: claims are classified, links resolve, forbidden words stay out."""

import os
import re
import sys
import unittest

TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

STATUS_PREFIXES = ("verified here", "verified on a proxy only", "tested locally", "hypothesis", "not tested", "**no**")
NEGATIONS = re.compile(r"\b(not|never|no|nor|without|isn't|is not|rather than)\b", re.IGNORECASE)
FORBIDDEN = re.compile(r"\b(production|platform)\b", re.IGNORECASE)


def markdown_files():
    for base, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "tmp")]
        for name in files:
            if name.endswith(".md"):
                yield os.path.join(base, name)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class ReadmeTests(unittest.TestCase):
    def claims_rows(self):
        text = read(os.path.join(REPO, "README.md"))
        section = text.split("## What is verified and what is not", 1)[1].split("\n## ", 1)[0]
        rows = [l for l in section.splitlines() if l.startswith("|") and not l.startswith("| :--") and not l.startswith("| Claim")]
        return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]

    def test_every_claim_has_a_known_status(self):
        rows = self.claims_rows()
        self.assertGreaterEqual(len(rows), 10)
        for claim, status, evidence in rows:
            self.assertTrue(status.lower().startswith(STATUS_PREFIXES), f"unclassified claim: {claim!r} -> {status!r}")

    def test_verified_claims_cite_something_that_exists(self):
        log = read(os.path.join(REPO, "experiments", "experiment-log.md"))
        for claim, status, evidence in self.claims_rows():
            if not status.lower().startswith(("verified", "tested locally")):
                continue
            ids = re.findall(r"\bE\d\b", evidence)
            paths = re.findall(r"`([^`]+)`", evidence)
            self.assertTrue(ids or paths, f"no evidence named for {claim!r}")
            for exp in ids:
                self.assertIn(f"### {exp}:", log, f"{exp} is not an entry in the experiment log")
            for path in paths:
                if "/" in path or path.endswith((".sh", ".md", ".py")):
                    if path.startswith("hive-check") or " " in path:
                        continue
                    self.assertTrue(os.path.exists(os.path.join(REPO, path)), f"{path} named as evidence does not exist")

    def test_hypothesis_rows_are_not_in_the_verified_list(self):
        for claim, status, evidence in self.claims_rows():
            if "hypothesis" in status.lower():
                self.assertFalse(status.lower().startswith("verified"), claim)

    def test_forbidden_words_only_appear_as_denials(self):
        offenders = []
        for path in markdown_files():
            rel = os.path.relpath(path, REPO).replace(os.sep, "/")
            if rel.startswith("research/") and rel.endswith("note.md"):
                pass  # research notes are held to the same rule
            in_fence = False
            for number, line in enumerate(read(path).splitlines(), start=1):
                if line.strip().startswith("```"):
                    in_fence = not in_fence
                if FORBIDDEN.search(line) and not NEGATIONS.search(line):
                    offenders.append(f"{rel}:{number}: {line.strip()[:100]}")
        self.assertEqual(offenders, [], "\n".join(offenders))

    def test_relative_markdown_links_resolve(self):
        broken = []
        for path in markdown_files():
            base = os.path.dirname(path)
            for target in re.findall(r"\]\(([^)\s]+)\)", read(path)):
                if re.match(r"^(https?:|mailto:|#)", target):
                    continue
                clean = target.split("#", 1)[0]
                if clean and not os.path.exists(os.path.normpath(os.path.join(base, clean))):
                    broken.append(f"{os.path.relpath(path, REPO)} -> {target}")
        self.assertEqual(broken, [], "\n".join(broken))

    def test_version_matches_the_changelog(self):
        version = read(os.path.join(REPO, "VERSION")).strip()
        match = re.search(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", read(os.path.join(REPO, "CHANGELOG.md")), re.M)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), version)

    def test_research_folders_are_dated_and_indexed(self):
        index = read(os.path.join(REPO, "research", "README.md"))
        for name in sorted(os.listdir(os.path.join(REPO, "research"))):
            full = os.path.join(REPO, "research", name)
            if os.path.isdir(full):
                self.assertTrue(re.match(r"^\d{4}-\d{2}-\d{2}-[a-z0-9-]+$", name), name)
                self.assertIn(name, index, f"{name} is not listed in research/README.md")
                self.assertTrue(os.path.isfile(os.path.join(full, "note.md")), name)


if __name__ == "__main__":
    unittest.main()
