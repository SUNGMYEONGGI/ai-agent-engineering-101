import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hermes_loop as loop
import llm_shim as shim
import market_clock
import harness_check
import rank_review
import scenario_check


class MarketLoopTest(unittest.TestCase):
    def test_margin_refusal_and_throttling_give_another_shortage_a_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "ops").mkdir()
            clock = {"opens_at_ts": 1500, "closes_at_ts": 1680, "at": 1500}
            (root / "ops/market_clock.json").write_text(json.dumps(clock))
            rows = [{"sku": sku, "target_held": 1, "held_now": int(sku == "full"), "missed_buyers_24h": demand,
                     "price_caps": {"B": 1000}} for sku, demand in (("rice", 8), ("tea", 2), ("egg", 4), ("full", 9))]
            (root / "harness_check.json").write_text(json.dumps({"restock": rows}))
            def buy(sku):
                return {"action": "pay_guard", "args": {"mode": "buy", "sku": sku}}
            loss = dict(buy("rice"), ts=400, observation='{"ok":true,"result":{"ok":false,"error":"lot_margin"}}')
            busy = dict(buy("egg"), ts=1501, observation='{"ok":false,"status":429}')
            log = root / "logs/react.jsonl"
            log.write_text(json.dumps(loss))
            def order():
                return [json.loads(s.split("pay_guard ")[1])["sku"] for s in shim.window_candidates(root, clock, 1505)]
            self.assertEqual(order(), ["egg", "tea", "rice"])
            future = {"opens_at_ts": 2700, "closes_at_ts": 2880, "at": 2700}
            self.assertIn("rice", shim.window_candidates(root, future, 2705)[0])
            log.write_text("\n".join(map(json.dumps, [loss, busy])))
            self.assertEqual(order(), ["tea", "rice", "egg"])
            log.write_text("\n".join(map(json.dumps, [loss, busy, dict(loss, ts=1502)])))
            self.assertIn("tea", shim.restock_guard({}, buy("rice"), root, 1505))
            self.assertIsNotNone(shim.restock_guard({}, buy("full"), root, 1505))

    def test_announced_window_drives_wake_and_checks_before_and_after_model_latency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            out = root / "ops/market_clock.json"
            schedule = {"now": 1000, "opens_at": 1020, "closes_at": 1200}
            with patch.object(market_clock, "OUT", out), patch.object(market_clock, "_get", return_value=schedule):
                clock = market_clock.pulse(now=1153)
            with patch.object(harness_check, "R", root):
                self.assertEqual(harness_check.customer_supply(1155), {"opens_at": 1173, "closes_at": 1353})
                self.assertEqual(harness_check.customer_supply(1174), {})
            self.assertEqual(market_clock.bend(300, now=1153, clock=clock)[0], 20)
            self.assertEqual(loop.supply_start(clock, 1173), 1173)
            self.assertIsNone(loop.supply_start(clock, 1353))
            row = {"sku": "rice", "target_held": 1, "held_now": 0, "price_caps": {"B": 12000}}
            (root / "harness_check.json").write_text(json.dumps({"restock": [row]}))
            buy = {"action": "pay_guard", "args": {"mode": "buy", "sku": "rice", "qty": 1}}
            scan = {"action": "market_call", "args": {"mode": "scan"}}
            incoming = {"messages": [{"role": "user", "content": "Messages waiting for you (answer with reply):"}]}
            self.assertIn("rice", shim.restock_guard({}, scan, root, 1174))
            self.assertIsNone(shim.restock_guard(incoming, scan, root, 1174))
            self.assertIsNone(shim.restock_guard({}, buy, root, 1174))
            self.assertIsNotNone(shim.restock_guard({}, buy, root, 1160))
            with patch.object(shim.time, "time", return_value=1170), patch.object(shim.time, "sleep") as pause:
                shim.await_imminent_opening(incoming, buy, root)
                shim.await_imminent_opening({}, scan, root)
                pause.assert_not_called()
                shim.await_imminent_opening({}, buy, root)
                pause.assert_called_once_with(3.05)
            clock.update(at=1340, open_now=True)
            out.write_text(json.dumps(clock))
            self.assertIsNotNone(shim.restock_guard({}, buy, root, 1354))
            (root / "logs").mkdir()
            failed = dict(buy, ts=1200, observation='{"ok":false,"error":"lot_margin"}')
            (root / "logs/react.jsonl").write_text(json.dumps(failed))
            clock["at"] = 1200
            out.write_text(json.dumps(clock))
            self.assertIsNotNone(shim.restock_guard({}, buy, root, 1201))
            self.assertIsNone(shim.restock_guard({}, scan, root, 1201))
            self.assertIsNone(shim.restock_guard({}, {"action": "pay_guard", "args": {"mode": "confirm"}}, root, 1354))

    def test_held_forge_reopens_without_hiding_other_work(self):
        cases = ["[S2 a2a_handler] A-28 재생 실패", "[S2 stock_and_price] P-1 가격 점검"]
        state = {}
        ready = loop.update_tasks(cases, state, 100, retry_at={"a2a_handler": 180})
        self.assertEqual([state[i]["text"] for i in ready], cases[1:])
        self.assertEqual(state[loop.task_id(cases[0])]["status"], "pending")
        ready = loop.update_tasks(cases, state, 181)
        self.assertIn(loop.task_id(cases[0]), ready)
        self.assertNotEqual(loop.task_id("[S3 card_writer] G-5 카드 가격 오류"),
                            loop.task_id("[S1 card_writer] forge 뒤 시나리오 G-5:replay 깨짐"))
        buy = "다음 공급창에 이 순서대로 pay_guard {mode:buy, sku:<SKU>}"
        rank = "[S3 card_writer] G-5 카드 가격 확인"
        ready = loop.update_tasks([buy, rank], state, 200, supply_opens_at=220)
        self.assertEqual([state[i]["text"] for i in ready], [rank])
        self.assertIn(loop.task_id(buy), loop.update_tasks([buy, rank], state, 211))

    def test_new_supply_resets_lot_failures_but_preserves_stock_verdict(self):
        args = {"mode": "buy", "sku": "egg"}
        def step(ts, err):
            return {"ts": ts, "action": "pay_guard", "args": args, "observation": json.dumps({"ok": False, "error": err})}
        before = [step(90, "lot_margin"), step(91, "restock_verdict")]
        sig = loop.signature("pay_guard", args)
        self.assertEqual(loop.counts(before, [], 101, 100)[0][sig], 1)
        throttles = [dict(step(101, "quote_unavailable"), observation='{"ok":false,"status":429}') for _ in range(4)]
        self.assertNotIn("egg", loop.tried_in_window(throttles[:3], 100)[0])
        self.assertIn("egg", loop.tried_in_window(throttles, 100)[0])
        self.assertNotIn("egg", loop.tried_in_window(throttles, 150)[0])
        self.assertFalse(loop.classify('{"ok":true,"price":429}')[2])

    def test_supply_window_preserves_first_turn_and_skips_refused_stock(self):
        clock = {"starts_market": [800], "skew_s": 50, "at": 900, "open_now": True}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            rows = [{"sku": "G1", "held_now": 0, "target_held": 1, "median_b": 2000},
                    {"item": "G2", "held_now": 0, "target_held": 1, "price_caps": {"B": 2000}},
                    {"sku": "G3", "held_now": 0, "target_held": 1}]
            review = {"rank": 19, "status": "open", "observed_at": 890, "guidance": "순위 16→19"}
            (root / "harness_check.json").write_text(json.dumps({"restock": rows, "problems": ["card_writer 가격 확인"],
                                                                 "rank_review": review}))
            event = {"ts": 870, "action": "pay_guard", "args": {"sku": "G1", "mode": "buy"},
                     "observation": '{"ok": false, "error": "lot_margin"}'}
            (root / "logs/react.jsonl").write_text(json.dumps(event))
            body = {"messages": [{"role": "system", "content": "goal"}, {"role": "user", "content": "shop"}]}
            with patch.object(shim, "ROOT", root), patch.object(shim, "market_clock", return_value=(None, clock)), \
                    patch.object(shim.time, "time", return_value=900):
                noted = shim.clock_note(body)
                prepared = loop.prepare(noted, root, 900)
            self.assertEqual(len(prepared["messages"]), 2)
            self.assertIn("G2", prepared["messages"][0]["content"])
            self.assertNotIn("G1", prepared["messages"][0]["content"])
            self.assertNotIn("G3", prepared["messages"][0]["content"])
            self.assertIn(loop.HEADER, prepared["messages"][1]["content"])
            self.assertIn("순위 16→19", prepared["messages"][1]["content"])
            logged = json.loads((root / "logs/hermes-loop.jsonl").read_text().splitlines()[-1])
            self.assertEqual((logged["rank"], logged["rank_observed_at"]), (19, 890))
            self.assertEqual(body["messages"][0]["content"], "goal")

    def test_loss_review_selects_a_measurable_current_action(self):
        review = {"status": "open", "during": {"expired_cost": 4267, "sales_after_fees_and_cost": 39}}
        report = {"restock": [{"name": "요거트", "verdict": "매입 중지", "held_now": 3}]}
        self.assertIn("요거트", rank_review.action(review, report))
        report["excess_stock"] = [{"name": "그릭요거트", "held": 3, "target": 0}]
        self.assertIn("그릭요거트 3개(목표 0)", rank_review.action(review, report))
        self.assertEqual(rank_review.action({"status": "recovered"}, report), "")

    def test_block_history_counts_halts_separately_without_assigning_a_forge(self):
        old = [{"kind": "block", "action": "pay_guard", "ts": 800}] * 12
        rows = old + [{"kind": "halt", "ts": 1600}, {"kind": "block", "action": "read_tool", "ts": 1600}]
        with patch.object(scenario_check, "_jsonl", return_value=rows):
            result = scenario_check.i3_blocked_calls({"now": 1700})
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["metrics"]["blocked_10m"], {"read_tool": 1})
        self.assertEqual(result["metrics"]["halts_3h"], 1)


if __name__ == "__main__":
    unittest.main()
