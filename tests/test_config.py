import tempfile
import unittest
from pathlib import Path
from unittest import mock

import standup_bot.cli as standup
from standup_bot.cli import load_config


class LoadConfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.env"
        self.path.write_text('# comment\nTELEGRAM_CHAT_ID="42"\nLLM_ENABLED=false\n')
        patcher = mock.patch.object(standup, "CONFIG_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_reads_the_file(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(load_config(), {"TELEGRAM_CHAT_ID": "42", "LLM_ENABLED": "false"})

    def test_env_overrides_a_key_in_the_file(self):
        with mock.patch.dict("os.environ", {"LLM_ENABLED": "true"}, clear=True):
            self.assertEqual(load_config()["LLM_ENABLED"], "true")

    def test_env_sets_a_key_missing_from_the_file(self):
        with mock.patch.dict("os.environ", {"CLAUDE_MODEL": "sonnet"}, clear=True):
            self.assertEqual(load_config()["CLAUDE_MODEL"], "sonnet")

    def test_unrelated_env_vars_are_ignored(self):
        with mock.patch.dict("os.environ", {"HOME": "/x", "PATH": "/bin"}, clear=True):
            self.assertNotIn("HOME", load_config())

    def test_works_without_a_file(self):
        self.path.unlink()
        with mock.patch.dict("os.environ", {"TELEGRAM_CHAT_ID": "7"}, clear=True):
            self.assertEqual(load_config(), {"TELEGRAM_CHAT_ID": "7"})


if __name__ == "__main__":
    unittest.main()
