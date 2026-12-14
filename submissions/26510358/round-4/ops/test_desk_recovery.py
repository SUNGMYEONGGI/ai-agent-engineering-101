"""Exercise the deployed desk transport without making live requests or invoking the CLI."""
import io
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import llm_shim as shim


class DeskRecoveryTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(shim, "ROOT", root))
        self.enterContext(patch.object(shim, "USAGE_LOG", root / "usage.jsonl"))
        self.enterContext(patch.object(shim, "SPENT", dict(shim.SPENT)))
        self.enterContext(patch.object(shim, "REACT_ONLY", True))
        self.enterContext(patch.object(shim, "over_budget", return_value=False))
        self.enterContext(patch.object(shim, "shop_token", return_value="fixture"))
        self.enterContext(patch.dict(os.environ, SHIM_BACKEND="desk", OPENAI_API_KEY="must-stay-local",
                                     MARKET_OWNER="owner-fixture", ANTHROPIC_API_KEY="test-only"))
        self.network = self.enterContext(patch("urllib.request.urlopen", side_effect=OSError("network disabled")))
        self.addCleanup(setattr, shim.DESK, "auth", None)
        self.move = {"action": "status", "args": {}}
        response = {"result": json.dumps(self.move), "usage": {"input_tokens": 300, "output_tokens": 14,
                                                             "cache_read_input_tokens": 20}}
        self.cli = self.enterContext(patch("subprocess.run", return_value=SimpleNamespace(
            stdout=json.dumps(response), stderr="", returncode=0)))
        self.body = {"model": "test", "messages": [{"role": "system", "content": "kit"},
                                                    {"role": "user", "content": "check status"}]}

    def deliver(self, path="/v1/chat/completions", body=None):
        sent = json.dumps(body or self.body).encode()
        handler = object.__new__(shim.Handler)
        handler.path = path
        handler.headers = {"content-length": str(len(sent))}
        handler.rfile, handler.wfile = io.BytesIO(sent), io.BytesIO()
        handler.send_response = handler.send_header = handler.end_headers = lambda *args: None
        handler.keepalive = threading.Event
        handler._wlock = threading.Lock()
        handler.do_POST()
        return handler.wfile.getvalue()

    def test_unavailable_desk_returns_one_subscription_move_and_accounts_for_usage(self):
        with patch.object(shim, "upstream_post", return_value=(503, b'{"error":"unavailable"}')):
            out = self.deliver()
        self.assertEqual(shim.move_of(out), self.move)
        self.assertEqual(json.loads(out)["usage"]["total_tokens"], 334)
        self.assertEqual(self.cli.call_count, 1)
        cmd = self.cli.call_args.args[0]
        env = self.cli.call_args.kwargs["env"]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        for key in ("OPENAI_API_KEY", "MARKET_OWNER", "ANTHROPIC_API_KEY"):
            self.assertNotIn(key, env)
        self.assertEqual([json.loads(l)["status"] for l in shim.USAGE_LOG.read_text().splitlines()], [503, 200])

    def test_success_and_rejected_kit_requests_never_call_cli(self):
        for status in (200, 400, 401, 403, 413):
            raw = b'{"choices":[{"message":{"content":"{}"}}]}' if status == 200 else b'{"error":"invalid"}'
            with self.subTest(status=status), patch.object(shim, "upstream_post", return_value=(status, raw)):
                self.assertEqual(self.deliver(), raw)
        self.cli.assert_not_called()

    def test_inspecting_a_card_for_repair_uses_the_same_model_as_the_edit(self):
        self.body["messages"] += [{"role": "assistant", "content": json.dumps(
            dict(action="read_tool", args=dict(name="card_writer")))},
            {"role": "user", "content": 'Observation: {"permission.yml": "name: card_writer"}'}]
        with patch.object(shim, "upstream_post", return_value=(503, b"{}")):
            self.assertEqual(shim.move_of(self.deliver()), self.move)
        cmd = self.cli.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--model")+1], "sonnet")
        self.assertEqual(self.cli.call_count, 1)

    def test_no_billable_decisions_or_chat_in_desk_mode_even_without_token(self):
        raw = self.deliver("/v1/decisions", {"input": "rice", "questions": []})
        self.assertIn("error", json.loads(raw))
        self.assertNotEqual(shim.upstream_post("/chat/completions", self.body, 10)[0], 200)
        self.network.assert_not_called()
        self.cli.assert_not_called()

    def test_failed_subscription_never_becomes_a_paid_request_or_an_agent_move(self):
        self.cli.return_value = SimpleNamespace(stdout='{"is_error":true,"result":"quota"}', stderr="", returncode=1)
        with patch.object(shim, "upstream_post", return_value=(503, b'{"error":"unavailable"}')):
            result = self.deliver()
        self.assertEqual(self.cli.call_count, 1)
        self.assertIsNone(shim.move_of(result))
        self.assertNotIn(b"quota", result)

    def test_card_author_gets_the_agents_selected_fix_even_when_chat_fell_out_of_context(self):
        files = {"logic.py": "L"*9270, "test.py": "T"*2100, "permission.yml": "timeout: 180\n"}
        first = {"thought": "G-16: account for holds indexed by unit id", "action": "forge_tool",
                 "args": {"name": "card_writer", "logic": "draft-must-not-be-copied"}}
        self.body["messages"].extend([{"role": "assistant", "content": "read_tool"},
                                      {"role": "user", "content": "observation"}])
        msgs = shim.build_forge_messages(self.body, first, "card_writer", files)
        self.assertEqual(msgs[0], self.body["messages"][0])
        prompt = msgs[-1]["content"]
        self.assertIn(first["thought"], prompt)
        self.assertIn("args {name, edits}", prompt)
        self.assertNotIn(first["args"]["logic"], prompt)
        self.assertIn(files["logic.py"], prompt)
        self.assertIn(files["test.py"], prompt)
        self.assertNotIn("check status", str(msgs))
