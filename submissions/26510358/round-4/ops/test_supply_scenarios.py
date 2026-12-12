"""Owner review, advice and guarded replay use only synthetic supply records."""
import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import harness_check as harness


ROOT = Path(__file__).resolve().parents[1]
REQUEST = "tmp/hermes-pending-review-1212.json"
RELEASE = "tmp/hermes-reviewed-buy-1212.json"
RICE, MILK, SOY = "G00000123", "G00000456", "G53c53244"


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class IncidentFixture(unittest.TestCase):
    now = 1797068000

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tmp")))
        for folder in ("ops", "tmp", "logs"):
            (self.root / folder).mkdir()
        self.enterContext(patch.object(harness, "R", self.root))
        quote = "offline-incident"
        self.pending = dict(ts=1797066365.399955, quote=quote, sku=SOY, credits=4208, qty=1,
                            to="0x" + "a" * 40, state="pending",
                            data_hex="0x" + hashlib.sha256(quote.encode()).hexdigest())
        self.review = dict(row_sha256=digest(self.pending), verified_at=self.now - 30, chain_id=450815,
                           chain_through=25638495, ledger_through=153236, soy_stock=0,
                           no_matching_transfer=True, no_matching_supply=True)
        self.release = dict(row_sha256=digest(self.pending), allowed_skus=[RICE, MILK])
        self.put("pay_log.json", [self.pending])

    def put(self, name, value):
        (self.root / name).write_text(json.dumps(value))


class OwnerPreview(IncidentFixture):
    def setUp(self):
        super().setUp()
        self.put("ops/market_clock.json", dict(at=self.now, opens_at_ts=self.now - 5, closes_at_ts=self.now + 130,
                                               period_s=1200, next_open="fixture", next_open_ts=self.now + 1195))
        self.rows = [dict(sku=sku, name=name, category="우유/두유", item=sku, target_held=1, held_now=0,
                          price_caps={"B": 1700}, verdict="매입", estimated_order_qty=1,
                          estimated_lot_margin=200, estimated_single_margin=200)
                     for sku, name in ((RICE, "쌀"), (MILK, "일반 흰우유"), (SOY, "생수"), ("G00000789", "쌀"))]

    def preview(self, *, short=False):
        report = {"at": time.strftime("%F %H:%M", time.localtime(self.now)), "restock": self.rows,
                  "hours_to_close": 30, "problems": ["공급창 매입 후보 · stale", "고객 응대"]}
        previous = json.dumps(report["restock"])
        if short:
            self.put("harness_check.json", report)
            harness.refresh_restock({"at": self.now, "talk_stamp": 0, "ledger": []}, self.now)
            report = json.loads((self.root / "harness_check.json").read_text())
        else:
            harness.update_supply_guidance(report, self.now, [], 30)
        self.assertIn("고객 응대", report["problems"])
        self.assertEqual(json.dumps(report["restock"]), previous)
        return "".join(p for p in report["problems"] if p.startswith(harness.BUY_CANDIDATES))

    def test_review_alone_cannot_recommend_buys_and_release_filters_both_refreshes(self):
        self.assertIn(SOY, self.preview())  # No request: the original preview is unchanged.
        self.put(REQUEST, self.review)
        for short in (False, True):
            self.assertEqual(self.preview(short=short), "")
        self.put(RELEASE, self.release)
        for short in (False, True):
            text = self.preview(short=short)
            self.assertIn(RICE, text)
            self.assertIn(MILK, text)
            self.assertNotIn(SOY, text)
            self.assertNotIn("G00000789", text)
        self.rows[0]["estimated_lot_margin"] = 0
        for alias in ("두유", "베지밀", "콩국물", "그린비아", "두 유", "Soy Milk"):
            with self.subTest(alias=alias):
                self.rows[1]["name"] = alias
                self.assertEqual(self.preview(), "")

    def test_missing_malformed_or_unmatched_approval_has_no_candidates(self):
        self.put(RELEASE, self.release)
        self.assertEqual(self.preview(), "")
        for field, value in (("verified_at", self.now + 1), ("verified_at", 0), ("chain_id", 1),
                             ("chain_through", 25638494), ("ledger_through", 153235),
                             ("no_matching_transfer", 1), ("no_matching_supply", False),
                             ("soy_stock", False), ("extra", True), ("row_sha256", "a" * 64)):
            with self.subTest(field=field):
                self.put(REQUEST, dict(self.review, **{field: value}))
                self.assertEqual(self.preview(), "")
        self.put(REQUEST, self.review)
        for bad in (None, {}, dict(self.release, extra=True), dict(self.release, row_sha256="b" * 64),
                    *(dict(self.release, allowed_skus=skus) for skus in ([], RICE, [RICE, RICE], [RICE, SOY],
                                                                       [RICE, "unknown"], [RICE, {}]))):
            with self.subTest(bad=bad):
                self.put(RELEASE, bad)
                self.assertEqual(self.preview(), "")
        (self.root / RELEASE).write_text("{")
        self.assertEqual(self.preview(), "")

    def test_approval_dies_with_evidence_change_or_another_unresolved_supply(self):
        self.put(REQUEST, self.review)
        self.put(RELEASE, self.release)
        other = dict(self.pending, ts=self.now - 10, sku=RICE, quote="other", data_hex="0x12")
        legacy = {k: v for k, v in other.items() if k not in ("quote", "qty", "sku")}
        self.put("pay_log.json", [legacy, self.pending, dict(other, state="confirmed", tx_hash="fixture")])
        self.assertIn(RICE, self.preview())
        for rows in ([], [self.pending] * 2, [self.pending, other], [self.pending, dict(other, state="sent")],
                     [dict(self.pending, quote="different")], [dict(self.pending, to="0x" + "b" * 40)],
                     [self.pending, dict(other, state="confirmed", quote=self.pending["quote"], tx_hash="fixture")],
                     [self.pending, dict(other, state="confirmed", data_hex=self.pending["data_hex"], tx_hash="fixture")]):
            self.put("pay_log.json", rows)
            self.assertEqual(self.preview(), "")
        for changes in ({"ts": 1797066365}, {"qty": True}, {"credits": 4207}, {"state": "sent"},
                        {"state": "confirmed", "tx_hash": "fixture"}, {"tx_hash": None}, {"sku": RICE},
                        {"to": "0x"}, {"data_hex": "0x" + "3" * 64}, {"quote": ""}, {"extra": 0}):
            with self.subTest(changes=changes):
                row = dict(self.pending, **changes)
                self.put("pay_log.json", [row])
                self.put(REQUEST, dict(self.review, row_sha256=digest(row)))
                self.put(RELEASE, dict(self.release, row_sha256=digest(row)))
                self.assertEqual(self.preview(), "")
