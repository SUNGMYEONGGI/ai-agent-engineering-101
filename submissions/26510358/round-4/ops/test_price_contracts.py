"""Published card refresh, ordinary price changes and the observed expiry-cost window."""
import unittest
from unittest.mock import patch

import scenario_check as sc


class PriceContractsTest(unittest.TestCase):
    now = 1800000000

    def item(self, sku, name, price):
        return {"sku": sku, "name": name, "grade": "B", "units": ["u-" + sku], "price": price,
                "expires_at": self.now + 7 * 86400}

    def test_other_product_having_the_old_price_does_not_mask_stale_card(self):
        tea = self.item("tea", "둥굴레차", 2503)
        rice = self.item("rice", "쌀 5kg", 2503)
        card = {"description": "둥굴레차 B등급 2503원", "products": [tea, rice]}
        catalog = [dict(tea, price=2538), rice]
        with patch.object(sc, "_load", return_value=card):
            self.assertEqual(sc.g5_card_prices({"catalog": catalog})["n"], 1)
            card["products"][0] = catalog[0]
            self.assertEqual(sc.g5_card_prices({"catalog": catalog})["n"], 1)
            card["description"] = "둥굴레차 B등급 2538원"
            self.assertIsNone(sc.g5_card_prices({"catalog": catalog}))

    def test_card_opens_with_regular_stock_and_handles_clearance_only(self):
        regular = self.item("tea", "둥굴레차", 2538)
        clearance = dict(self.item("rice", "쌀", 9900), grade="C")
        def judge(desc, products):
            with patch.object(sc, "_load", return_value={"description": desc, "products": products}):
                return sc.g4_card_first_grade({"catalog": [regular, clearance]})
        marked = "떨이 · 쌀 C등급 9900원 (남은 10시간)"
        self.assertIsNone(judge("둥굴레차 B등급 2538원 · " + marked, [regular, clearance]))
        self.assertIsNone(judge(marked, [clearance]))
        self.assertIsNotNone(judge(marked, [regular, clearance]))
        self.assertIsNotNone(judge("떨이 · 쌀 C등급 9900원", [clearance]))
        self.assertIsNotNone(judge("쌀 C등급 9900원 (남은 10시간)", [clearance]))
        self.assertIsNotNone(judge("둥굴레차 B등급 2538원 · 둥굴레차 B등급 2538원", [regular]))

    def price(self, age, price, cost=500, unit="u-tea", **overrides):
        item = dict(self.item("tea", "둥굴레차", price), units=[unit], price_changed_at=self.now-age-150, **overrides)
        return sc.price_observation(self.now-age, [item], 150, {unit: {"cost": cost, "kind": "food"}})

    def judge(self, *rows):
        with patch.object(sc, "_jsonl", return_value=rows):
            return sc.p1_price_churn({"now": self.now})

    def test_regular_changes_and_exact_boundaries(self):
        before = self.price(5000, 1000)
        on_time = self.price(3700, 1020)
        exact_hour = self.price(100, 1100)
        self.assertEqual(self.judge(before, on_time, exact_hour)["status"], "pass")
        self.assertEqual(self.judge(before, on_time, self.price(101, 1100))["n"], 1)
        self.assertEqual(self.judge(before, self.price(100, 1019))["n"], 1)

    def test_expiry_timesale_and_floor_corrections_are_exempt(self):
        start = self.price(600, 1000)
        for middle in [self.price(300, 1010, time_sale=True), self.price(300, 1010, expires_at=self.now+2000),
                       self.price(300, 1010, cost=780)]:
            with self.subTest(middle=middle):
                res = self.judge(start, middle)
                self.assertEqual(res["metrics"]["exempt_changes"], 1)
                self.assertEqual(res["status"], "pass")

    def test_gaps_replacements_and_legacy_observations_do_not_prove_churn(self):
        start = self.price(1200, 1000)
        end = self.price(10, 1010)
        for rows in [(start, {"ts": self.now-600, "p": {}, "terms": {}}, end),
                     (start, self.price(10, 1010, unit="new")), ({"ts": self.now-600, "p": start["p"]}, end)]:
            with self.subTest(rows=rows):
                self.assertEqual(self.judge(*rows)["status"], "skip")

    def test_expiry_to_revenue_ratio_zero_and_window(self):
        def event(age, kind, **data):
            return {"ts": self.now - 100 - age, "kind": kind, "data": data}
        loss = event(7000, "expire", shop="Hermes Shop", cost=500)
        other = event(10, "settle", shop="other", amount=25000)
        sale = event(100, "settle", shop=sc.SHOP_URL, amount=2000)
        old = event(90000, "expire", shop="Hermes Shop", cost=98000)
        future = event(-100, "settle", shop=sc.SHOP_URL, amount=8000)
        ctx = {"now": self.now, "report": {"replies": {"clock_skew_s": 100}},
               "ledger": [loss, old, future, other, sale]}
        r = sc.e8_expiry_cost(ctx)
        self.assertEqual(r["metrics"], {"expiry_cost": 500, "settlement_amount": 2000, "observed_hours": 1.9})
        self.assertIn("25.0%", r["action"])
        ctx["ledger"] = [loss]
        self.assertIn("관측 매출 0", sc.e8_expiry_cost(ctx)["action"])


if __name__ == "__main__":
    unittest.main()
