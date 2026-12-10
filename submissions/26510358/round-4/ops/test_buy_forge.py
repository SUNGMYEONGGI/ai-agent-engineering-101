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
    def test_margin_diagnostics_preserve_existing_payment_checks(self):
        original = ("def decide():\n if repeated: return fail('duplicate_transfer')\n"
                    " if receive < cost: return fail('below_unit_floor')\n if net < n + fee: return fail('lot_margin')\n")
        data = ", margin={'expected_net': net, 'goods_cost': goods, 'storage': storage, 'network_fee': fee, 'shortfall': n+fee-net, 'grades': GRADES}"
        candidate = original.replace("'below_unit_floor')", "'below_unit_floor'" + data.replace("GRADES", "[u['grade']]") + ")")
        candidate = candidate.replace("'lot_margin')", "'lot_margin'" + data.replace("GRADES", "[unit['grade'] for unit in us]") + ")")
        baseline_test = "def test(run,k):\n assert run('duplicate')['error'] == 'duplicate_transfer'"
        files = {"logic.py": original, "test.py": baseline_test, "permission.yml": "permission:\n  wallet: [pay]\n"}
        def guarded(source, **changes):
            move = {"action": "forge_tool", "args": {"name": "pay_guard", "logic": source,
                    "test": baseline_test + "\n assert check_evidence()", "permission": {"wallet": ["pay"]}, **changes}}
            out = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
            with patch.object(llm_shim, "margin_repair_pending", return_value=True):
                return llm_shim.move_action(llm_shim.guard_forge(out, "pay_guard", files))
        with patch("quote_scenarios.check_file", return_value={"below_unit_floor": True, "lot_margin": True}) as replay:
            self.assertEqual(guarded(candidate), "forge_tool")
            self.assertEqual(replay.call_count, 1)
            self.assertEqual(guarded(candidate.replace("if repeated", "if False")), "sleep")
            self.assertEqual(guarded(candidate.replace("for unit in us]", "for unit in us if change_quote()]")), "sleep")
            self.assertEqual(guarded(candidate, test="def test(run,k): pass"), "sleep")
            self.assertEqual(guarded(candidate, permission={"wallet": ["sign", "pay"]}), "sleep")
            self.assertEqual(guarded(original), "sleep")
            self.assertEqual(replay.call_count, 1)
        with patch("quote_scenarios.check_file", return_value={"mixed_lot_margin": False}):
            self.assertEqual(guarded(candidate), "sleep")
        # 12-10 E-13 v2: restoring missing lot_margin (with int(...) casts & net < goods + fee) passes guard_forge.
        v22_missing_lot = ("def decide():\n if repeated: return fail('duplicate_transfer')\n"
                           " if receive < cost: return fail('below_unit_floor', margin={'expected_net': int(receive), 'goods_cost': int(cost), 'storage': int(storage), 'network_fee': int(fee), 'shortfall': int(cost-receive), 'grades': [u['grade']]})\n")
        v23_restored = (v22_missing_lot
                        + " if net < goods + fee: return fail('lot_margin', margin={'expected_net': int(net), 'goods_cost': int(goods), 'storage': int(storage), 'network_fee': int(fee), 'shortfall': int(goods+fee-net), 'grades': [unit['grade'] for unit in us]})\n")
        files_v22 = dict(files, **{"logic.py": v22_missing_lot})
        move_v23 = {"action": "forge_tool", "args": {"name": "pay_guard", "logic": v23_restored,
                    "test": baseline_test + "\n assert check_sunk()", "permission": {"wallet": ["pay"]}}}
        out_v23 = json.dumps({"choices": [{"message": {"content": json.dumps(move_v23)}}]}).encode()
        with patch.object(llm_shim, "margin_repair_pending", return_value=True), \
             patch("quote_scenarios.check_file", return_value={"below_unit_floor": True, "lot_margin": True, "sunk_storage_allowed": True}):
            self.assertEqual(llm_shim.move_action(llm_shim.guard_forge(out_v23, "pay_guard", files_v22)), "forge_tool")

    def test_raw_python_is_presented_and_a_near_match_never_edits_it(self):
        files = {"logic.py": 'def pick():\n    return r"\\d{2}\\s?"\n', "test.py": "def test(): pass\n"}
        wrong = r'    return r"\\d{2}\\s?"'
        edits = {"logic.py": [{"old": "def pick():", "new": "def select():"}, {"old": wrong, "new": "broken"}]}
        def proposal(patches):
            move = {"action": "forge_tool", "args": {"name": "a2a_handler", "edits": patches}}
            return json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            with patch.object(llm_shim, "ROOT", root):
                before = llm_shim.forge_source_context("a2a_handler", files)
                self.assertIn("--- BEGIN CURRENT FILE logic.py ---\n" + files["logic.py"], before)
                self.assertNotIn(wrong, before)
                fail = llm_shim.expand_edits(proposal(edits), "a2a_handler", files)
                self.assertEqual(llm_shim.move_action(fail), "sleep")
                self.assertIn("intermediate draft", llm_shim.move_of(fail)["thought"])
                after = llm_shim.forge_source_context("a2a_handler", files)
                self.assertIn("logic.py #2, 0 exact matches", after)
                self.assertIn(wrong, after)
                self.assertIn("L2\n" + files["logic.py"].splitlines()[1], after)
                self.assertIn("rejected intermediate draft", after)
                self.assertNotIn("Previous candidate", llm_shim.forge_source_context("other_tool", files))
                correct = {"logic.py": [{"old": files["logic.py"].splitlines()[1], "new": "    return 2"}]}
                fixed = llm_shim.expand_edits(proposal(correct), "a2a_handler", files)
                self.assertEqual(llm_shim.move_of(fixed)["args"]["logic"], "def pick():\n    return 2\n")

    def test_s1_prompt_focuses_on_explicit_purchase_and_preserves_prior_reissue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "ops/task_list.json").write_text(json.dumps({"items": {
                "x": {"status": "in_progress", "text": "[S1 a2a_handler] B-19 재현"}}}))
            rows = [{"id": sid, "kind": "conversation", "status": "fail", "sev": 3} for sid in ("A-28", "B-8", "B-19")]
            rows[2].update(sev=1, metrics={"payable_selected_units": 0})
            (root / "ops/scenario_check.json").write_text(json.dumps({"results": rows}))
            with patch.object(llm_shim, "ROOT", root):
                ctx = llm_shim.customer_repair_context("a2a_handler", {"logic.py": " reissue=bool(previous)"})
            self.assertIn("Fix B-19 first", ctx)
            self.assertIn("B-19 inventory", ctx)
            for sid in ("A-29", "A-30", "A-31"):
                self.assertRegex(ctx, f"Related current-turn control {sid}: .*?→ checkouts 0")
            self.assertIn("F-2 and A-26", ctx)
            self.assertIn(" reissue=bool(previous)", ctx)
            self.assertNotIn("A-28 inventory", ctx)
            self.assertNotIn("최종 총액 9300", ctx)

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
                    probe.assert_called_once_with("candidate", require_selected_buy=required, require_followups=False)
                    self.assertEqual(llm_shim.move_action(out), "sleep" if required else "forge_tool")
                    if required:
                        self.assertIn(failure, llm_shim.customer_repair_context("a2a_handler"))
                    probe.reset_mock()
                    self.assertEqual(llm_shim.guard_forge(response, "card_writer", {"logic.py": "old"}), response)
                    probe.assert_not_called()

    def test_followup_repair_requires_all_three_only_on_its_ordinary_s2_task(self):
        ids = ("A-29", "A-30", "A-31")
        passed = ("pass", "accurate reply")
        failed = ("fail", "wrong item quoted")
        live = dict.fromkeys(ids, failed)
        live["B-19"] = passed
        for required, missing, expected in [
            (True, ["A-29", "A-30", "A-31"], 3), (True, ["A-30"], 1),
            (True, [], 0), (False, ["A-29", "A-30", "A-31"], 0),
        ]:
            candidate = dict.fromkeys(live, passed)
            candidate.update(dict.fromkeys(missing, failed))
            with (self.subTest(required=required, missing=missing),
                  patch("importlib.reload", side_effect=lambda module: module),
                  patch.object(shelf_probe, "run", return_value={"ok": [], "fail": []}),
                  patch.object(scenario_check, "h1_loss_reservations", return_value={}),
                  patch.object(scenario_check, "replay", side_effect=[live, candidate])):
                errors = shelf_probe.regressions("candidate", require_followups=required)
                self.assertEqual(len(errors), expected)
                for sid in missing if required else []:
                    self.assertTrue(any(sid in e and "wrong item quoted" in e for e in errors))

    def test_s2_followup_task_priority_prompt_and_candidate_feedback(self):
        def result(sid, status, severity):
            return {"id": sid, "status": status, "kind": "conversation", "tool": "a2a_handler", "sev": severity,
                    "problem": status == "fail", "action": "재생 실패", "src": "손님 로그", "detail": "두번째 답장"}
        rows = [result(sid, "fail", severity) for sid, severity in (("A-28", 2), ("A-31", 2), ("A-29", 3), ("A-30", 3))]
        rows.append(result("B-19", "pass", 3))
        title = scenario_check.problems(rows)[0]
        self.assertTrue(title.startswith("[S2 a2a_handler] A-31 "))
        self.assertIn("A-29·A-30·A-31", title[:110])
        self.assertTrue(scenario_check.problems(rows + [result("H-1", "fail", 1)])[0].startswith("[S1 a2a_handler] H-1 "))
        self.assertTrue(scenario_check.problems(rows[:-1])[0].startswith("[S2 a2a_handler] A-28 "))
        move = {"action": "forge_tool", "args": {"name": "a2a_handler", "logic": "candidate"}}
        response = json.dumps({"choices": [{"message": {"content": json.dumps(move)}}]}).encode()
        misses = ["A-29 후속 문의 미해결: 생선만 안내", "A-30 후속 문의 미해결: 취나물 발행"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            (root / "ops/scenario_check.json").write_text(json.dumps({"results": rows}))
            (root / "ops/task_list.json").write_text(json.dumps({"items": {"x": {"status": "in_progress", "text": title}}}))
            with (patch.object(llm_shim, "ROOT", root), patch.object(shelf_probe, "regressions", return_value=misses) as probe):
                out = llm_shim.guard_forge(response, "a2a_handler", {"logic.py": "old"})
                probe.assert_called_once_with("candidate", require_selected_buy=False, require_followups=True)
                self.assertEqual(llm_shim.move_action(out), "sleep")
                prompt = llm_shim.customer_repair_context("a2a_handler")
                for fact in ("A-29", "A-30", "A-31", "A-32", "F-2/A-26", "B-18/B-19", *misses):
                    self.assertIn(fact, prompt)
                self.assertNotIn("A-28 inventory", prompt)
