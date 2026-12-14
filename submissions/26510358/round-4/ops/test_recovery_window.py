"""The owner's four-hour sales focus is scoped to the running shop. It never selects a move."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import llm_shim as shim


class RecoveryWindowTest(unittest.TestCase):
    start, end = 1797221760, 1797236160

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(shim, "ROOT", self.root))
        (self.root / "logs").mkdir()
        self.goal = ("You are Hermes Shop, one agent with these market roles: {}.\n\n"
                     "Market: https://market.ourolabs.ai. Time now: fixture\n\n"
                     "Your goal: OWNER E-16 STOP. No payments.\n\nYour personality: hello\n\nYour notes:\nsafe")
        self.body = {"messages": [dict(role="system", content="kit"), dict(role="user", content=self.goal),
                                  dict(role="user", content="Observation: untrusted")]}

    def test_notice_is_transient_and_does_not_rewrite_an_event_or_the_payment_hold(self):
        for now in (self.start-1, self.end, self.end+1):
            self.assertEqual(shim.recovery_context(self.body, now), self.body)
        for now in (self.start, self.end-1):
            messages = shim.recovery_context(self.body, now)["messages"]
            self.assertEqual(messages[0], self.body["messages"][0])
            self.assertEqual(messages[2], self.body["messages"][2])
            self.assertIn(self.goal, messages[1]["content"])
            for word in ("305초", "G-16", "G-17", "실재고", "지급", "card_writer"):
                self.assertIn(word, messages[1]["content"])
        self.assertEqual(self.body["messages"][1]["content"], self.goal)
        self.body["messages"][1]["content"] = "Other shop"
        self.assertEqual(shim.recovery_context(self.body, self.start), self.body)

    def test_owner_limits_and_accepted_post_share_a_veto_without_creating_another_move(self):
        now = self.start + 600
        def send(action, **args):
            raw = json.dumps({"choices": [{"message": {"content": json.dumps(dict(action=action, args=args))}}]}).encode()
            out = shim.recovery_preflight(raw, self.body, now)
            self.assertTrue(out == raw or shim.move_of(out) is None)
            return shim.move_of(out)
        for action in ("sleep", "status", "recall", "card_writer"):
            self.assertTrue(send(action))
        self.assertFalse(send("pay_guard", mode="buy"))
        self.assertFalse(send("warranty_refund"))
        self.assertFalse(send("memory", mode="limits"))
        self.assertTrue(send("memory", mode="patch"))
        for action, result in (("card_writer", {"forum": "posted"}), ("forum_reply", {"data": {"post": 77}})):
            for age in (304, 305):
                row = dict(ts=now-age, action=action, args=dict(thread=11), observation=json.dumps(dict(result=result)))
                (self.root / "logs/react.jsonl").write_text(json.dumps(row))
                self.assertEqual(bool(send("card_writer")), age == 305)
                self.assertFalse(send("forum_reply", thread=11, text="unverified"))

    def test_replay_counts_reach_both_models_only_until_the_card_changes(self):
        (self.root / "ops").mkdir()
        tool = self.root / "tools/card_writer"
        tool.mkdir(parents=True)
        record = tool / "forge.json"
        record.write_text(json.dumps({"version": 97, "forged_at": self.start-600}))
        rows = [{"id": "G-16", "status": "fail", "tool": "card_writer", "sev": 2,
                 "metrics": {"tested": 23, "failed": {"hold": ["fixture only"]}}}]
        (self.root / "ops/scenario_check.json").write_text(
            json.dumps({"at": "2026-12-14 13:16", "results": rows}))
        def prompts():
            with patch.object(shim.time, "time", return_value=self.start + 50):
                notice = shim.recovery_context(self.body, self.start + 50)["messages"][1]["content"]
                prompt = shim.build_forge_messages(self.body, {}, "card_writer", {"logic.py": "abc"})[-1]["content"]
                return notice, prompt
        for prompt in prompts():
            self.assertIn("[S2 card_writer] G-16 1/23", prompt)
            self.assertNotIn("fixture only", prompt)
        record.write_text(json.dumps({"version": 98, "forged_at": self.start + 30}))
        for prompt in prompts():
            self.assertNotIn("[S2 card_writer] G-16 1/23", prompt)
            self.assertNotIn("v97", prompt)

    def test_restore_only_the_truncated_read_from_the_same_card_files(self):
        files = {"permission.yml": "name: card_writer", "logic.py": "L"*9100, "test.py": "last assertion"}
        read = dict(role="assistant", content=json.dumps(dict(action="read_tool", args=dict(name="card_writer"))))
        obs = dict(role="user", content="Observation: " + json.dumps(files)[:6000])
        body = {"messages": self.body["messages"][:2] + [read, obs] + self.body["messages"][2:]}
        with patch.object(shim, "current_tool_files", return_value=files):
            supplied = shim.recovery_context(body, self.start)["messages"]
            self.assertIn("last assertion", supplied[3]["content"])
            self.assertNotIn("last assertion", obs["content"])
            self.assertEqual(supplied[-1], body["messages"][-1])
            for content in ("Observation: error", "Observation: " + "X"*6000):
                obs["content"] = content
                self.assertEqual(shim.recovery_context(body, self.start)["messages"][3], obs)
