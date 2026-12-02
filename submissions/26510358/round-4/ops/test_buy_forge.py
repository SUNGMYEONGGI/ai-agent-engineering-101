"""A candidate for an active, reproduced B-19 sale block must complete the buyer's choice."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import llm_shim
import scenario_check
import shelf_probe


class SelectedBuyForgeTest(unittest.TestCase):
    def test_target_requires_a_pass_only_for_a_reproduced_sale_block(self):
        blocked = ("fail", "buy has no signed egg", {"payable_selected_units": 0})
        other_failure = ("fail", "first quote omits rice")
        passed = ("pass", "one signed egg")
        for required, live, candidate, reject in [
            (True, blocked, blocked, True), (True, blocked, other_failure, True),
            (True, blocked, passed, False), (False, blocked, blocked, False),
            (True, other_failure, other_failure, False),
        ]:
            with (self.subTest(required=required, live=live[1], candidate=candidate[1]),
                  patch("importlib.reload", side_effect=lambda module: module),
                  patch.object(shelf_probe, "run", return_value={"ok": [], "fail": []}),
                  patch.object(scenario_check, "h1_loss_reservations", return_value={}),
                  patch.object(scenario_check, "replay", side_effect=[{"B-19": live}, {"B-19": candidate}])):
                errors = shelf_probe.regressions("candidate", require_selected_buy=required)
                self.assertEqual(bool(errors), reject)
                if reject:
                    self.assertIn(candidate[1], errors[0])

    def test_guard_returns_the_rejected_candidate_evidence_to_the_next_forge(self):
        move = {"action": "forge_tool", "args": {"name": "a2a_handler", "logic": "candidate"}}
        response = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        failure = "B-19 구매 선택 미해결: buyer received rice after choosing an egg"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            (root / "ops/scenario_check.json").write_text(json.dumps({
                "results": [{"id": "B-19", "status": "fail", "kind": "conversation"}]}))
            for title, required in [("[S1 a2a_handler] B-19 결제서 누락", True), ("[S2 a2a_handler] A-28", False)]:
                (root / "ops/task_list.json").write_text(json.dumps({
                    "items": {"task": {"status": "in_progress", "text": title}}}))
                with (patch.object(llm_shim, "ROOT", root),
                      patch.object(shelf_probe, "regressions", return_value=[failure] if required else []) as probe):
                    out = llm_shim.guard_forge(response, "a2a_handler", {"logic.py": "old"})
                    probe.assert_called_once_with("candidate", require_selected_buy=required)
                    self.assertEqual(llm_shim.move_action(out), "sleep" if required else "forge_tool")
                    if required:
                        self.assertIn(failure, llm_shim.customer_repair_context("a2a_handler"))
                    probe.reset_mock()
                    self.assertEqual(llm_shim.guard_forge(response, "card_writer", {"logic.py": "old"}), response)
                    probe.assert_not_called()
