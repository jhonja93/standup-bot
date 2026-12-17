import io
import json
import unittest
import urllib.error
from unittest import mock

import standup_bot.cli as standup
from standup_bot.cli import ask_llm


def fake_response(body):
    response = mock.MagicMock()
    response.__enter__.return_value = io.BytesIO(json.dumps(body).encode())
    return response


class ApiProvidersTest(unittest.TestCase):
    def call(self, cfg, body):
        with mock.patch.object(standup.urllib.request, "urlopen", return_value=fake_response(body)) as urlopen:
            out = ask_llm(cfg, "system prompt", "data")
        request = urlopen.call_args.args[0]
        return out, request, json.loads(request.data)

    def test_anthropic_messages_api(self):
        cfg = {"LLM_PROVIDER": "anthropic", "LLM_MODEL": "claude-x", "LLM_API_KEY": "sk-1"}
        out, request, payload = self.call(cfg, {"content": [{"type": "text", "text": " Done "}]})
        self.assertEqual(out, "Done")
        self.assertEqual(request.full_url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-1")
        self.assertEqual(request.get_header("Anthropic-version"), standup.ANTHROPIC_API_VERSION)
        self.assertEqual(payload["system"], "system prompt")
        self.assertEqual(payload["messages"], [{"role": "user", "content": "data"}])
        self.assertNotIn("temperature", payload)  # API version 2026-10-21 rejects it

    def test_openai_compatible_with_custom_url_and_no_key(self):
        cfg = {"LLM_PROVIDER": "openai", "LLM_MODEL": "llama3", "LLM_API_URL": "http://localhost:11434/v1/"}
        out, request, payload = self.call(cfg, {"choices": [{"message": {"content": "Done"}}]})
        self.assertEqual(out, "Done")
        self.assertEqual(request.full_url, "http://localhost:11434/v1/chat/completions")
        self.assertIsNone(request.get_header("Authorization"))  # local servers need no key
        self.assertEqual([m["role"] for m in payload["messages"]], ["system", "user"])

    def test_http_error_says_why(self):
        error = urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b'{"error": "model not found"}'))
        cfg = {"LLM_PROVIDER": "openai", "LLM_MODEL": "nope"}
        with mock.patch.object(standup.urllib.request, "urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 404.*model not found"):
                ask_llm(cfg, "s", "d")


class ConfigErrorsTest(unittest.TestCase):
    def test_api_providers_require_a_model(self):
        with self.assertRaisesRegex(RuntimeError, "LLM_MODEL is required"):
            ask_llm({"LLM_PROVIDER": "openai"}, "s", "d")

    def test_anthropic_requires_a_key(self):
        with self.assertRaisesRegex(RuntimeError, "LLM_API_KEY is required"):
            ask_llm({"LLM_PROVIDER": "anthropic", "LLM_MODEL": "m"}, "s", "d")

    def test_unknown_provider(self):
        with self.assertRaisesRegex(RuntimeError, "unknown LLM_PROVIDER"):
            ask_llm({"LLM_PROVIDER": "gpt"}, "s", "d")


class ClaudeCodeTest(unittest.TestCase):
    def model_arg(self, cfg):
        with mock.patch.object(standup, "run", return_value="Done") as run:
            self.assertEqual(ask_llm(cfg, "s", "d"), "Done")
        cmd = run.call_args.args[0]
        self.assertIn("--tools", cmd)
        return cmd[cmd.index("--model") + 1] if "--model" in cmd else None

    def test_default_provider_and_model_names(self):
        self.assertIsNone(self.model_arg({}))
        self.assertEqual(self.model_arg({"CLAUDE_MODEL": "sonnet"}), "sonnet")  # name before 1.2
        self.assertEqual(self.model_arg({"CLAUDE_MODEL": "sonnet", "LLM_MODEL": "opus"}), "opus")


if __name__ == "__main__":
    unittest.main()
