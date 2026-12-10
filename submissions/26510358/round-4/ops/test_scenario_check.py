"""Regression checks for the evidence behind buyer scenarios; no market requests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scenario_check as sc


class ScenarioEvidenceTest(unittest.TestCase):
    now = 1_800_000_000

    def test_only_current_refusals_supply_exact_quote_costs(self):
        now = self.now
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "tools/pay_guard").mkdir(parents=True)
            (root / "tools/pay_guard/forge.json").write_text(json.dumps({"forged_at": now - 60}))
            def step(age, sku, code, qty=1, **fields):
                result = {"ok": False, "error": code, **fields}
                return json.dumps({"ts": now - age, "action": "pay_guard", "args": {"mode": "buy", "sku": sku, "qty": qty},
                                   "observation": json.dumps({"ok": True, "result": result})})
            # 12-10 E-13 v2: lot_margin excludes sunk storage (required = goods_cost + network_fee = 1150, shortfall = 1150 - 1120 = 30).
            data = dict(expected_net=1120, goods_cost=1100, storage=80, network_fee=50, shortfall=30, grades=["C"])
            log = root / "logs/react.jsonl"
            log.write_text("\n".join([step(61, "old", "lot_margin"), step(6, "rice", "lot_margin", margin=data),
                                      step(2, "milk", "below_unit_floor"), step(1, "egg", "restock_verdict")]))
            result = sc.refused_quote_costs({"now": now})
            self.assertEqual(result["n"], 1)
            self.assertEqual(result["metrics"]["refusals_by_sku"], {"rice": 1, "milk": 1})
            self.assertEqual(result["metrics"]["reasons_by_sku"],
                             {"rice": {"lot_margin": 1}, "milk": {"below_unit_floor": 1}})
            self.assertEqual(result["metrics"]["last_verified_quote"]["rice"]["shortfall"], 30)
            self.assertEqual(result["metrics"]["last_verified_quote"]["rice"]["grades"], ["C"])
            log.write_text(step(6, "rice", "lot_margin", margin=data))
            self.assertEqual(sc.refused_quote_costs({"now": now})["status"], "pass")
            log.write_text(step(6, "rice", "lot_margin", margin=dict(data, shortfall=3)))
            self.assertEqual(sc.refused_quote_costs({"now": now})["n"], 1)
            for grades, qty in (([], 1), (["C", "A"], 1), (["B"], 2), (["unknown"], 1)):
                with self.subTest(grades=grades, qty=qty):
                    log.write_text(step(6, "rice", "lot_margin", qty, margin=dict(data, grades=grades)))
                    self.assertEqual(sc.refused_quote_costs({"now": now})["n"], 1)
            log.write_text(step(6, "rice", "lot_margin", 2, margin=dict(data, grades=["A", "C"])))
            self.assertEqual(sc.refused_quote_costs({"now": now})["status"], "pass")
            log.write_text(step(6, "rice", "below_unit_floor", 2, margin=dict(data, goods_cost=1121, shortfall=1)))
            self.assertEqual(sc.refused_quote_costs({"now": now})["status"], "pass")

    def test_posted_price_overage_compares_the_cited_grade(self):
        def result(grade):
            row = {"at": self.now, "buyer": "손님", "text": "게시판에는 UCC 커피 C등급 5,308원이라고 봤어요.",
                   "co": [{"price": 5731, "claim": grade}]}
            return sc.b6_posted_price({"cust": lambda h: [row]})

        self.assertIsNone(result("B"))
        self.assertIsNone(result(None))
        self.assertEqual(result("C")["n"], 1)

    def test_logged_total_checks_labels_against_one_issued_checkout(self):
        def ask(reply, prices):
            return {"at": self.now, "text": "총액 얼마인가요?", "reply": reply,
                    "co": [{"price": p} for p in prices]}
        good = "상품가 9000원, 수수료 300원, 총액 9300원"
        good_row = ask(good, [9000])
        wrong_row = ask("상품가 9000원, 수수료 9300원, 총액 300원", [9000])
        self.assertEqual(sc.b8_total({"cust": lambda h: [good_row]})["status"], "pass")
        self.assertEqual(sc.b8_total({"cust": lambda h: [good_row, wrong_row]})["n"], 1)
        self.assertEqual(sc.b8_total({"cust": lambda h: [ask(good, [9000, 9000])]})["status"], "skip")

    def test_traffic_uses_one_buyer_sample(self):
        now = self.now
        talks = [{"ts": now, "from_role": "buyer", "to": shop} for shop in ["A"] * 4 + ["B"] * 2 + ["C"]]
        talks += [{"ts": now, "to": "Hermes Shop", "from_role": "shop"},
                  {"ts": now - 3601, "to": "Hermes Shop", "from_role": "buyer"}]
        t = sc.traffic_sample(talks, now)
        self.assertEqual((t["ours"], t["top_median"], t["sample"]), (0, 2, 7))
        self.assertEqual(sc.i11_traffic({"report": {"traffic": t}, "now": now})["n"], 1)
        self.assertEqual(sc.i11_traffic({"report": {"traffic": t}, "now": now + 1300})["status"], "skip")

    def test_g14_requires_village_radar_ad_and_forbids_literal_tag(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "tools/card_writer").mkdir(parents=True)
            (root / "ops/village_radar.json").write_text('{"ts": 100, "forum_ad_155": "[Hermes] ad"}')
            (root / "tools/card_writer/logic.py").write_text("AD='forum_ad_155'\ntext='[광고]['+AD+']'")
            self.assertEqual(sc.g14_forum_radar_ad({})["n"], 1)
            (root / "tools/card_writer/logic.py").write_text(
                "vr=json.loads(Path('ops/village_radar.json').read_text())\ntext=vr.get('forum_ad_155','')"
            )
            self.assertIsNone(sc.g14_forum_radar_ad({}))

    def test_returns_count_dates_in_korea_and_load_legacy_rows(self):
        midnight = sc.datetime(2026, 12, 2, tzinfo=sc.KST).timestamp()
        def row(ts, text, buyer="손님-0001"):
            return {"ts": ts, "them": text, "you": "확인", "claimed_from": buyer}
        rows = [row(midnight - 5, "두유 있나요?"), row(midnight + 4, "재고 있나요?"),
                row(midnight + 2, "서명이 안 맞아 재발급 부탁해요"), row(midnight + 3, "쌀 있어요?", "가게"),
                row(midnight + 500, "미래 문의", "미래-0002")]
        with tempfile.TemporaryDirectory() as d, patch.object(sc, "R", Path(d)):
            (Path(d) / "customers.jsonl").write_text("\n".join(map(json.dumps, rows)))
            ctx = {"now": midnight + 60, "cust": lambda h: sc._customers(midnight + 60, h)}
            metrics = sc.return_visits(ctx)["metrics"]
        self.assertEqual([metrics[k] for k in ("unique_buyers", "return_buyers", "return_days", "support", "shopping")],
                         [1, 1, 1, 1, 0])

    def test_shelf_price_change_waits_for_a_matching_probe(self):
        observed = sc.datetime.fromtimestamp(self.now, sc.KST).strftime("%Y-%m-%d %H:%M")
        ctx = {"now": self.now, "catalog": [{"name": "쌀", "price": 3000, "grade": "B", "units": ["u1"]}]}
        probe = {"at": observed, "ok": [], "fail": [{"item": "쌀 B 3500", "why": "어제 가격"}]}
        with patch.object(sc, "_load", return_value=probe):
            self.assertEqual(sc.h2_shelf(ctx)["status"], "skip")
            probe["ok"].append("쌀 B 3000")
            self.assertIsNone(sc.h2_shelf(ctx))
            probe["fail"].append({"item": "쌀 B 3000"})
            self.assertEqual(sc.h2_shelf(ctx)["n"], 1)

    def test_feedback_only_latest_attributed_per_household(self):
        def feeling(name, shop, age, positive):
            return dict(name=name, feeling_about=shop, feeling_at=self.now - age, feeling_good=positive)
        v = {"households": 500, "in_town": [feeling("가", "Hermes Shop", 30, False),
             feeling("가", "Hermes Shop", 10, True), feeling("나", "다른 가게", 5, True),
             feeling("다", "Hermes Shop", 90000, True)]}
        f = sc.household_feedback(v, self.now)
        self.assertEqual((f["positive"], f["negative"], f["attributed"]), (1, 0, 1))
        self.assertEqual(sc.public_feedback({"report": {}, "now": self.now})["status"], "skip")

    def test_decline_checks_issued_checkout_and_excludes_conditions(self):
        def inquiry(text, co):
            return dict(text=text, co=co, at=self.now, buyer="손님-0001")
        co = [{"unit": "u-1"}]
        rows = [inquiry("오늘은 안 사겠습니다.", co), inquiry("오늘은 안 사겠습니다.", []),
                inquiry("안 되면 오늘은 안 사겠습니다.", co), inquiry("양 많은 건 안 사겠소.", co)]
        with patch.object(sc, "_customers", return_value=rows):
            self.assertEqual(sc.c9_declined(self.now)["n"], 1)

    def test_settled_reissue_correlates_unit_with_clock_offset(self):
        def message(ts, unit, text, context):
            return dict(at=ts, text=text, buyer="A", co=[{"unit": unit}], context_id=context)
        ledger = [{"ts": self.now - 170, "kind": "settle",
                   "data": {"shop": sc.SHOP_URL, "buyer": "A", "order": "o-one", "unit": "u-one"}}]
        rows = [message(self.now - 60, "u-one", "결제서 주세요", "first"),
                message(self.now - 40, "u-one", "서명이 맞지 않습니다", "early"),
                message(self.now - 5, "u-two", "서명이 맞지 않습니다", "other"),
                message(self.now - 4, "u-two", "서명이 맞지 않습니다", "first")]
        ctx = {"now": self.now, "ledger": ledger, "report": {"replies": {"clock_skew_s": 154}}, "cust": lambda h: rows}
        self.assertEqual(sc.c11_settled_then_complains(ctx)["n"], 1)

    def test_popular_staple_under_target_is_flagged(self):
        # 12-08: rice B listed 13,139 while the harness target is 15,403 (30-day shelf)
        now = self.now
        targets = [{"sku": "R", "grade": "B", "target": 15403, "why": "인기 상시품 마진"},
                   {"sku": "X", "grade": "C", "target": 5000, "why": "원가 하한+5%"}]
        items = [{"sku": "R", "grade": "B", "price": 13139, "expires_at": now + 600 * 3600},
                 {"sku": "X", "grade": "C", "price": 3000, "expires_at": now + 600 * 3600}]
        self.assertEqual(sc.underpriced_staples(targets, items, now), [("R", "B", 13139, 15403)])
        items[0]["expires_at"] = now + 10 * 3600
        self.assertEqual(sc.underpriced_staples(targets, items, now), [])
        items[0].update(expires_at=now + 600 * 3600, price=15200)
        self.assertEqual(sc.underpriced_staples(targets, items, now), [])


if __name__ == "__main__":
    unittest.main()
