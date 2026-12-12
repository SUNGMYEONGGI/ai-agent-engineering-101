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
