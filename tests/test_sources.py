import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import standup_bot.cli as standup
from standup_bot.cli import Report, collect_memory, find_repos, repo_labels


class ProjectDirsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def repo(self, path):
        (self.tmp / path / ".git").mkdir(parents=True)
        return (self.tmp / path).resolve()

    def test_repos_from_several_roots_without_duplicates(self):
        a, b = self.repo("work/api"), self.repo("clients/web")
        self.repo("work/fork")
        (self.tmp / "work/not-a-repo").mkdir()
        roots = [self.tmp / "work", self.tmp / "clients", self.tmp / "work"]  # listed twice
        self.assertEqual(find_repos(roots, exclude=["fork"]), sorted([a, b]))

    def test_same_name_in_two_roots_gets_the_parent_folder(self):
        a, b, c = self.repo("work/api"), self.repo("clients/api"), self.repo("work/web")
        self.assertEqual(repo_labels([a, b, c]), {a: "work/api", b: "clients/api", c: "web"})


class MemoryRootTest(unittest.TestCase):
    def test_root_does_not_match_a_sibling_with_the_same_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp) / ".claude/projects"
            for name in ("-home-me-Documents-api", "-home-me-Documents", "-home-me-Documents2-api"):
                (projects / name / "memory").mkdir(parents=True)
                (projects / name / "memory/note.md").write_text(
                    f"---\ndescription: {name}\nmetadata:\n  type: project\n---\nbody\n")
            report = Report(since=datetime.now(timezone.utc) - timedelta(days=1))
            with mock.patch.dict(os.environ, {"HOME": tmp}):
                collect_memory(report, Path("/home/me/Documents"), exclude=[])
        self.assertEqual(report.errors, [])
        self.assertEqual(sorted(name for name, _, _ in report.memory), ["Documents", "api"])


if __name__ == "__main__":
    unittest.main()
