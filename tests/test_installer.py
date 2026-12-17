import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import standup_bot.cli as cli
from standup_bot import installer


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.units = self.tmp / "units"
        self.config = self.tmp / "config" / "config.env"
        for patcher in (mock.patch.object(installer, "UNITS_DIR", self.units),
                        mock.patch.object(cli, "CONFIG_PATH", self.config),
                        mock.patch.object(installer.subprocess, "run")):  # no real systemctl/loginctl
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_creates_a_private_config_and_never_overwrites_it(self):
        installer.install()
        self.assertIn("TELEGRAM_BOT_TOKEN", self.config.read_text())
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)
        self.config.write_text("TELEGRAM_BOT_TOKEN=mine\n")
        installer.install()
        self.assertEqual(self.config.read_text(), "TELEGRAM_BOT_TOKEN=mine\n")

    def test_service_runs_this_python(self):
        installer.install()
        service = (self.units / installer.SERVICE).read_text()
        self.assertIn(f"ExecStart={installer.exec_start()}", service)
        self.assertNotIn("@EXEC_START@", service)

    def test_replaces_a_symlinked_timer_instead_of_writing_through_it(self):
        # install.sh before 1.1 linked the timer to the clone's file.
        original = self.tmp / "clone-timer"
        original.write_text("clone's own file\n")
        self.units.mkdir()
        (self.units / installer.TIMER).symlink_to(original)
        installer.install()
        self.assertFalse((self.units / installer.TIMER).is_symlink())
        self.assertIn("OnCalendar=", (self.units / installer.TIMER).read_text())
        self.assertEqual(original.read_text(), "clone's own file\n")

    def test_uninstall_removes_units_and_keeps_the_config(self):
        installer.install()
        installer.uninstall()
        self.assertFalse((self.units / installer.SERVICE).exists())
        self.assertFalse((self.units / installer.TIMER).exists())
        self.assertTrue(self.config.exists())


class ExecStartTest(unittest.TestCase):
    def test_installed_package_runs_the_module(self):
        with mock.patch.object(installer, "source_tree", return_value=None), \
             mock.patch.object(installer.sys, "executable", "/venv/bin/python"):
            self.assertEqual(installer.exec_start(), "/venv/bin/python -m standup_bot")

    def test_clone_runs_its_standup_py_and_quotes_spaces(self):
        with mock.patch.object(installer, "source_tree", return_value=Path("/home/me/my code")), \
             mock.patch.object(installer.sys, "executable", "/usr/bin/python3"):
            self.assertEqual(installer.exec_start(), '/usr/bin/python3 "/home/me/my code/standup.py"')


if __name__ == "__main__":
    unittest.main()
