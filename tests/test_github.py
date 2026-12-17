import json
import unittest
from datetime import datetime, timezone
from unittest import mock

import standup_bot.cli as standup
from standup_bot.cli import Report, collect_github


class CollectGithubTest(unittest.TestCase):
    def gh_calls(self, owners, gh="gh"):
        """Search arguments collect_github passes to gh, with gh returning no PRs."""
        with mock.patch.object(standup, "run", return_value=json.dumps([])) as run:
            report = Report(since=datetime(2026, 12, 16, tzinfo=timezone.utc))
            collect_github(report, owners, gh)
        self.assertEqual(report.errors, [])
        return [c.args[0] for c in run.call_args_list if c.args[0][1:3] == ["search", "prs"]]

    def test_gh_bin_is_used_for_every_call(self):
        for cmd in self.gh_calls([], gh="/opt/gh/bin/gh"):
            self.assertEqual(cmd[0], "/opt/gh/bin/gh")

    def test_owners_limit_both_searches(self):
        searches = self.gh_calls(["my-company", "other-org"])
        self.assertEqual(len(searches), 2)  # authored and reviewed
        for cmd in searches:
            self.assertIn("--owner=my-company", cmd)
            self.assertIn("--owner=other-org", cmd)

    def test_no_owners_searches_everywhere(self):
        for cmd in self.gh_calls([]):
            self.assertFalse(any(a.startswith("--owner") for a in cmd))


if __name__ == "__main__":
    unittest.main()
