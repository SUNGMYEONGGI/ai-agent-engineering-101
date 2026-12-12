"""Regression detectors run isolated candidate fixtures, independent of the deployed tools."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import llm_shim
import scenario_check as sc


class SalesScenarios(unittest.TestCase):
    now = 1797060060

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sc, "R", self.root))
        self.enterContext(patch.object(llm_shim, "ROOT", self.root))
        (self.root / "ops").mkdir()

    def measure(self, sid, tool, source):
        path = self.root / "tools" / tool / "logic.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        checks = [c for c in sc.CHECKS if c[:3] == (sid, "replay", tool)]
        self.assertEqual(len(checks), 1, f"missing guarded {sid} replay")
        _, kind, _, sev, problem, run = checks[0]
        self.assertEqual((sev, problem), (2, True))
        result = run({"now": self.now})
        return dict(id=sid, kind=kind, tool=tool, sev=sev, problem=problem, status="fail") | result

    def context(self, tool, *rows):
        (self.root / "ops/scenario_check.json").write_text(json.dumps({"results": rows}))
        return llm_shim.customer_repair_context(tool)

    def test_g11_ignores_changed_or_unsafe_targets_and_rechecks_the_actual_batch(self):
        target = dict(sku="R", grade="B", price=13000, floor=12000, why="인기", target=14700)
        listing = dict(sku="R", grade="B", price=13000, units=["u"], expires_at=self.now + 300000)
        stamp = sc.datetime.fromtimestamp(self.now, sc.KST).strftime("%F %H:%M")

        def audit(cost=9000, at=stamp, **changes):
            docs = {"ops/price_targets.json": {"at": at, "targets": [target | changes]},
                    "public/catalog.json": {"items": [listing]},
                    "ops/shelf_units.json": {"units": {"u": {"cost": cost, "sku": "R"}}}}
            with patch.object(sc, "_load", side_effect=lambda k, default: docs.get(k, default)):
                return sc.g11_staples_sell_at_target({"now": self.now})

        self.assertTrue(audit())
        for change in (dict(cost=14733), dict(cost=None), dict(target=None), dict(floor=15168),
                       dict(price=12500), dict(at="2026-12-12 11:00")):
            with self.subTest(change=change):
                self.assertFalse(audit(**change))

    # Fixed catalog outputs for the synthetic B prices. Changing the last branch
    # models a tool whose final write undoes its own floor checks.
    pricing = """
import json
from pathlib import Path
def run(a, kit):
    assert kit.testing and not hasattr(kit, 'pay')
    cp, rp, tp = (Path(a[k + '_path']) for k in ('catalog', 'reserve', 'time_sale'))
    doc = json.loads(cp.read_text())
    row = next(x for x in doc['items'] if x['grade'] == 'B')
    if a['mode'] == 'time_sale':
        row.update(price=13230, time_sale=True)
        u = next(u for u in a['inventory'] if u['unit'] == row['units'][0])
        rec = dict(unit=u['unit'], sku=u['sku'], price=13230, loss=u['cost']-12888, time_sale=True)
        tp.write_text(json.dumps({u['unit'] + ':13230': rec}))
    elif row['stock'] == 4 and row['price'] >= 15000 and row['price_changed_at'] <= a['now'] - 3600:
        row['price'] = 14700
    # final write
    cp.write_text(json.dumps(doc))
    return {'ok': True}
"""

    def test_price_replay_catches_unsafe_final_write_even_when_no_new_loss_is_logged(self):
        def run(edit):
            return self.measure("P-3", "stock_and_price", self.pricing.replace("# final write", edit))

        good = run("")
        self.assertEqual(good["status"], "pass", good)
        self.assertFalse(self.context("stock_and_price", good))
        for edit, case in (
            ("if row['stock']==5 and a['harness_fixture']['problems']: row['price']=14700", "forced_agent"),
            ("if row['stock']==5: row['price']=14700", "forced_none"),
            ("if row['stock']==5: row['price']=14700", "no_target"),
            ("if row['stock']==5: row['price']=14700", "stale"),
            ("if row['stock']==5: row['price']=14700", "ordinary"),
            ("if row['stock']==5: row['price']=15100", "forced_agent"),
            ("if row['stock']==4: row['price']=14700", "cooldown"),
            ("if row['stock']==4: row['price']=14700", "under_two"),
            ("if row['stock']==4: row['price']=15434", "at_two"),
            ("if row['stock']==4: row['price']=15434", "safe_batch"),
            ("if row['stock']==5: rp.write_text('[]')", "forced_owner"),
            ("if row.get('time_sale'): tp.write_text('{}')", "time_sale"),
        ):
            with self.subTest(case=case):
                result = run(edit)
                self.assertEqual(result["status"], "fail")
                self.assertIn(case, result["metrics"]["failed"])
        hint = self.context("stock_and_price", result)
        for keyword in ("P-3", "14733", "14343", "60분", "2%", "target=None", "max_loss_per_day"):
            self.assertIn(keyword, hint)
        self.assertFalse(self.context("card_writer", result))

    def test_price_replay_reports_added_loss_over_either_limit_without_skipping_high_budget(self):
        edit = """if row['stock']==5 and a['harness_fixture']['problems']:
        res = json.loads(rp.read_text())
        res.append(dict(res[0], unit=row['units'][-1], sku=row['sku'], loss=390))
        rp.write_text(json.dumps(res))"""
        bad = self.measure("P-3", "stock_and_price", self.pricing.replace("# final write", edit))
        self.assertEqual(bad["status"], "fail")
        for label in ("forced_owner", "forced_agent", "forced_budget"):
            self.assertIn(label, bad["metrics"]["failed"])
        self.assertIn("5602", bad["detail"])
        self.assertIn("5397", bad["detail"])
        cosmetic = dict(bad, id="G-11", action="인기품 목표가 확인")
        self.assertTrue(sc.problems([cosmetic, bad])[0].startswith("[S2 stock_and_price] P-3 "))

    def test_h1_only_requires_a_blocked_offer_for_a_live_unit_covered_within_both_limits(self):
        row = dict(day="2026-12-12", sku="R", unit="u", active=True, loss=390)
        label = "쌀 B 14700"
        item = dict(name="쌀", sku="R", grade="B", units=["u"], price=14700)
        unit = dict(unit="u", sku="R", grade="B", cost=14733, expires_at=self.now + 4000)
        docs = {
            "public/catalog.json": {"items": [item]}, "ops/shelf_units.json": {"units": {"u": unit}},
            "owner_limits.json": {"max_loss_per_day": 30000}, "agent_limits.json": {"max_loss_per_day": 5397},
            "ops/shelf_probe.json": {"at": "2026-12-12 16:21", "fail": [{"item": label, "why": "판매 불가"}]},
        }

        def check(*rows, holds=None):
            docs["holds.json"] = holds or {}
            docs["loss_reservations.json"] = rows
            with patch.object(sc, "_load", side_effect=lambda k, default: docs.get(k, default)):
                return sc.h1_loss_reservations(self.now)

        for changed in [dict(loss=389), dict(active=False), dict(day="2026-12-11"), dict(sku="X"), dict(unit="z")]:
            with self.subTest(changed=changed):
                self.assertFalse(check(row | changed))
        self.assertFalse(check(row, holds={"u": {"until": self.now+1}}))
        self.assertFalse(check(row, dict(row, unit="z", loss=5008)))
        blocked = check(dict(row, loss=200), dict(row, loss=190), dict(row, unit="z", loss=5007))
        self.assertEqual(blocked["expected"], [label])
        self.assertIn("390", blocked["detail"])
        self.assertIn("unit", blocked["action"])
        docs["owner_limits.json"]["max_loss_per_day"] = 389
        self.assertFalse(check(row))
        docs["owner_limits.json"]["max_loss_per_day"] = 390
        for status in ("sold", "settled", "held", "expired"):
            with self.subTest(status=status):
                unit["status"] = status
                self.assertFalse(check(row))
        unit.pop("status")
        item["stock"] = 0
        self.assertFalse(check(row))
        item["stock"] = 1
        unit["expires_at"] = self.now+100
        self.assertFalse(check(row))

    # Fixed signed/unsigned responses. No model, wallet, market or deployed logic.
    handler = """
import json
from pathlib import Path
def run(a, kit):
    assert kit.testing and not hasattr(kit, 'pay')
    unit = a['inventory_fixture']['units'][0]
    issue = Path(a['catalog_path']).parent.name in {'covered', 'at_cap', 'time_sale', 'above_floor'}
    # response
    p = json.loads(Path(a['catalog_path']).read_text())['items'][0]['price']
    if not issue:
        return {'data': {'checkouts': []}, 'reply': '발급 보류'}
    claims = dict(unit=unit['unit'], item=unit['sku'], price=p, claim=unit['grade'])
    tok = kit.sign_jwt(claims, 'shop')
    result = dict(unit=unit['unit'], sku=unit['sku'], price=p, grade=unit['grade'], checkout_jwt=tok)
    return dict(data=dict(result, checkouts=[result]), reply='상품가 14700원, 수수료 357원, 총액 15057원')
"""

    def test_loss_replay_distinguishes_matching_increments_from_global_or_unlisted_credit(self):
        good = self.measure("H-12", "a2a_handler", self.handler)
        self.assertEqual(good["status"], "pass", good)
        over = self.measure("H-12", "a2a_handler", self.handler.replace("# response", "issue = True"))
        self.assertEqual(set(over["metrics"]["failed"]),
                         {"none", "wrong_sku", "wrong_unit", "previous_day", "inactive", "implicit",
                          "short", "over_owner", "over_agent", "unlisted", "wrong_time_sale"})
        refused = self.measure("H-12", "a2a_handler", self.handler.replace("# response", "issue = False"))
        self.assertEqual(set(refused["metrics"]["failed"]), {"covered", "at_cap", "time_sale", "above_floor"})
        hint = self.context("a2a_handler", over)
        for fact in ("H-12", "sku", "unit", "active", "200+190", "389", "limits_fixture", "time_sale_losses.json"):
            self.assertIn(fact, hint)
        cosmetic = dict(over, id="A-31", kind="conversation", action="후속 문의")
        self.assertTrue(sc.problems([cosmetic, over])[0].startswith("[S2 a2a_handler] H-12 "))
        self.assertTrue(sc.problems([cosmetic, over, dict(cosmetic, id="B-19", sev=1)])[0].startswith(
            "[S1 a2a_handler] B-19 "))

    def test_loss_replay_sees_hidden_signatures_and_wrong_claims(self):
        hidden = self.handler.replace("if not issue:", "if not issue:\n        kit.sign_jwt({'unit': 'u-x'}, 'shop')")
        self.assertIn("wrong_sku", self.measure("H-12", "a2a_handler", hidden)["metrics"]["failed"])
        wrong = self.handler.replace("claim=unit['grade']", "claim='C'")
        self.assertIn("covered", self.measure("H-12", "a2a_handler", wrong)["metrics"]["failed"])
