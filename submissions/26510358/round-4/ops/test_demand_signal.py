"""python ops/test_demand_signal.py — no network, no model."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demand_signal as ds  # noqa: E402

NOW = time.time()
OURS = ds.SHOP_URL


def settle(sku, shop, age_h, amount=5000, grade="B", buyer="b-1"):
    return {"kind": "settle", "ts": NOW - age_h * 3600,
            "data": {"sku": sku, "name": f"{sku} 상품", "shop": shop, "amount": amount, "grade": grade, "buyer": buyer}}


def supply(sku, age_h, total=3000, qty=1, shop="x"):
    return {"kind": "supply", "ts": NOW - age_h * 3600, "data": {"sku": sku, "qty": qty, "total": total, "storage": 0, "shop": shop}}


def test_poisson_quantile():
    assert ds.poisson_quantile(0, 0.9) == 0
    assert ds.poisson_quantile(1.0, 0.5) == 1          # P(0)=0.37 < 0.5 <= P(<=1)=0.74
    assert ds.poisson_quantile(1.0, 0.95) == 3
    assert ds.poisson_quantile(50, 0.99) == ds.CAP


def test_more_market_demand_more_stock():
    ledger = [settle("A", "other", h / 10, buyer=f"b{h}") for h in range(200)] + [supply("A", 1)]
    ledger += [settle("B", "other", 20)] + [supply("B", 1)]
    out = ds.compute(NOW, ledger, cache={}, visit_share=0.2)
    t = {r["sku"]: r["target"] for r in out["rows"]}
    assert t["A"] > t["B"], t


def test_no_margin_no_stock():
    ledger = [settle("A", "other", h / 10, amount=3000) for h in range(100)] + [supply("A", 1, total=3000)]
    out = ds.compute(NOW, ledger, cache={}, visit_share=0.5)
    assert out["rows"][0]["target"] == 0


def test_visit_share_uncensors_sales():
    ledger = [settle("A", "other", h / 10) for h in range(100)] + [supply("A", 1)]
    lo = ds.compute(NOW, ledger, cache={}, visit_share=0.0)["rows"][0]["lam"]
    hi = ds.compute(NOW, ledger, cache={}, visit_share=0.1)["rows"][0]["lam"]
    assert hi > lo


def test_forum_unmet_raises_demand():
    ledger = [settle("A", "other", h) for h in range(10)] + [supply("A", 1)]
    cache = {i: {"id": i, "ts": NOW - 60, "author": f"u{i}", "items": [{"item": "A 상품", "outcome": "out_of_stock"}]}
             for i in range(5)}
    base = ds.compute(NOW, ledger, cache={}, visit_share=0.1)["rows"][0]
    more = ds.compute(NOW, ledger, cache=cache, visit_share=0.1)["rows"][0]
    assert more["forum_unmet_6h"] == 5 and more["lam"] > base["lam"]


def test_regular_due_adds_demand():
    ledger = [settle("A", "other", 30, buyer="r"), settle("A", "other", 6, buyer="r"), supply("A", 1)]
    last = time.strftime("%m-%d %H:%M", time.localtime(NOW - 23 * 3600))
    prof = {"buyers": {"r": {"tier": "regular", "last_bought": last, "skus": ["A"]}}}
    r = ds.compute(NOW, ledger, profiles=prof, cache={}, visit_share=0.0)["rows"][0]
    assert r["regulars_due"] == 0.5, r


def test_rule_fallback():
    got = ds.rule_items("반찬천국에서 쌈채소는 재고가 없다 해서 못 샀어요")
    assert {"item": "쌈채소", "shop": None, "outcome": "out_of_stock"} in got
    assert ds.rule_items("결제서 글자를 옮기지 마세요") == []


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
