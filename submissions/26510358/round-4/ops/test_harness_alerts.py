import json
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import harness_check as harness


class HarnessAlertTest(unittest.TestCase):
    def test_forecast_and_direct_demand_have_different_evidence(self):
        base = {"sku": "milk", "held_now": 0, "target_held": 1, "ask_demand": 1, "median_b": 1200}
        direct = {**base, "direct_asks_24h": 6}
        forecast = {**base, "demand": "시장 수요 예측"}
        rows = [direct, forecast, {**forecast, "median_b": None}, {**forecast, "staple": True}]
        self.assertEqual(harness.demand_shortages(rows), ([direct], [forecast]))

    def test_age_does_not_change_the_requested_action(self):
        alerts = ["[S2 stock_and_price] P-1 가격이 자주 바뀜: 손님이 결제서를 대조함",
                  "과다 보유: 만료 임박분 타임세일 검토"]
        with tempfile.TemporaryDirectory() as tmp, patch.object(harness, "R", Path(tmp)):
            (Path(tmp) / "ops").mkdir()
            harness.persistence(alerts, 1000)
            found = harness.persistence(alerts, 8200)
        self.assertEqual(found, [a + " [처음 관측 후 120분]" for a in alerts])

    def test_restock_price_is_tied_to_sku_grade_and_observation_time(self):
        def sale(sku, grade, amount, at=100000):
            return {"kind": "settle", "ts": at, "data": {"sku": sku, "grade": grade, "amount": amount}}
        ledger = [sale("milk", "A", 1000), sale("milk", "A", 1200), sale("milk", "A", 1400),
                  sale("paste", "B", 2000), sale("milk", "B", 9999, 1)]
        rows = [{"sku": sku, "item": sku, "verdict": "매입", "median_b": 9000} for sku in ("milk", "paste", "other")]
        harness.attach_grade_prices(rows, ledger, 100000)
        self.assertEqual(rows[0]["price_caps"], {"A": 1176})
        self.assertIsNone(rows[0]["median_b"])
        self.assertEqual(rows[1]["median_b"], 2000)
        self.assertEqual(rows[1]["market_b_settles_24h"], 1)
        self.assertTrue(rows[2]["price_pending"])
        self.assertIsNone(rows[2]["median_b"])

    def test_forum_pitches_only_the_unmet_product_and_pack(self):
        now = 3000
        def post(post_id, text):
            return {"id": post_id, "role": "buyer", "author": "손님", "ts": now, "text": text}
        posts = [post(1, "취나물은 샀어요. 요거트는 품절이래요."),
                 post(2, "보리쌀 재고가 없었어요."), post(3, "두부 500g은 품절이래요."),
                 post(4, "계란은 아직 찾고 있어요."), post(5, "두부는 이미 샀고 요거트를 찾습니다.")]
        cache = {1: [("취나물", "bought"), ("요거트", "out_of_stock")], 2: [("보리쌀", "out_of_stock")],
                 3: [("두부", "out_of_stock")], 4: [("계란", "looking")],
                 5: [("두부", "looking"), ("요거트", "looking")]}
        cache = {i: {"src": "rule" if i == 5 else "llm", "items": [{"item": w, "outcome": oc} for w, oc in vals]}
                 for i, vals in cache.items()}
        catalog = [{"name": n, "grade": "B", "price": 3500, "units": [n]} for n in
                   ("쌀 5kg", "실큰두부 300g", "취나물", "그릭 요거트", "한계란 20구")]
        with patch.object(harness, "get", return_value=posts), patch("demand_signal.read_cache", return_value=cache):
            leads = harness.forum_leads(now, catalog)
        self.assertEqual([(x["thread"], x["item"]) for x in leads], [(1, "요거트"), (4, "계란")])

    def test_offered_item_in_a_mixed_inquiry_is_not_an_empty_stock_reply(self):
        rows = [{"at": 100, "claimed_from": "buyer", "text": "차·세제·빵 가격과 기한만 알려주세요.",
                 "reply": "둥굴레차 / C등급 / 1940 credits. 세제와 빵은 재고가 없습니다."}]
        with patch.object(harness, "lines", return_value=rows):
            self.assertEqual(harness.reissue_and_substitute(101, 1)["no_alt"], 0)

    def test_grade_that_always_arrives_near_expiry_is_not_bought(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"ts": 1000, "state": "confirmed", "sku": "fish", "units": [
                        {"sku": "fish", "grade": "C", "cost": 2549, "expires_at": 1000 + 4 * 3600},
                        {"sku": "fish", "grade": "B", "cost": 4780, "expires_at": 1000 + 15 * 3600}]},
                    {"ts": 2000, "state": "confirmed", "sku": "egg", "units": [
                        {"sku": "egg", "grade": "C", "cost": 4000, "expires_at": 2000 + 36 * 3600}]}]
            (root / "pay_log.json").write_text(json.dumps(rows))
            self.assertEqual(harness.short_life_grades(root), {("fish", "C")})

    def test_c_grade_the_market_does_not_buy_is_not_stock(self):
        import tempfile
        from collections import defaultdict
        by = defaultdict(list, {("rice", "B"): [1] * 200, ("rice", "C"): [1] * 4, ("tea", "C"): [1] * 30, ("tea", "B"): [1] * 70})
        self.assertTrue(harness.c_unwanted(by, "rice"))
        self.assertFalse(harness.c_unwanted(by, "tea"))
        ledger = [{"kind": "settle", "ts": 900, "data": {"sku": "rice", "grade": "B", "amount": 15000}}] * 20
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "public").mkdir()
            (root / "public/catalog.json").write_text(json.dumps({"items": [
                {"sku": "rice", "grade": "C", "units": ["u1", "u2"]}, {"sku": "rice", "grade": "B", "units": ["u3"]}]}))
            self.assertEqual(harness.dead_c_units(ledger, 1000, root), {"rice": 2})

    def test_tiny_per_call_limit_asks_for_a_limits_refresh(self):
        # 12-08 00:46: max_pay_per_call 1,206 blocked every B lot
        with tempfile.TemporaryDirectory() as tmp, patch.object(harness, "R", Path(tmp)):
            now = time.time()
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
            (Path(tmp) / "owner_limits.json").write_text(json.dumps({"max_pay_per_call": 465229, "max_pay_per_day": 604798, "max_loss_per_day": 27913}))
            (Path(tmp) / "agent_limits.json").write_text(json.dumps({"max_pay_per_call": 1206, "max_pay_per_day": 1, "max_loss_per_day": 1, "set_at": stamp}))
            self.assertTrue(any("1206원" in x for x in harness.agent_limits_check(now)))
            (Path(tmp) / "agent_limits.json").write_text(json.dumps({"max_pay_per_call": 30000, "max_pay_per_day": 1, "max_loss_per_day": 1, "set_at": stamp}))
            self.assertEqual(harness.agent_limits_check(now), [])


if __name__ == "__main__":
    unittest.main()
