"""Replay the two margin refusals with an offline market and no paying wallet."""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace


def replay(tool):
    row = {"item": "egg", "sku": "egg", "held_now": 0, "target_held": 1, "ask_demand": 1, "price_caps": {"B": 1500}}
    files = {"agent_limits.json": {"set_at": "2026-11-28 23:10", "max_pay_per_call": 25000, "max_pay_per_day": 28000},
             "owner_limits.json": {"min_balance": 3500000}, "harness_check.json": {"restock": [row]}}
    out = {}
    for goods, error, shortfall in ((1280, "below_unit_floor", 5), (1250, "lot_margin", 105)):
        total = goods + 30
        quote = {"quote": "fixture", "goods": goods, "storage": 30, "total": total,
                 "pay": {"wei": total * 1000, "to": "0x" + "1" * 40, "data": "0x"},
                 "units": [{"sku": "egg", "grade": "B", "cost": goods}]}
        fixtures = {"/api/chain": (200, {"credit_wei": 1000, "network_fee_credits": 100, "market_fee_bps": 100}),
                    "/api/inventory": (200, {"balance": 3600000, "units": []}), "quote": (402, quote)}
        args = {"mode": "buy", "now": 1795875103, "sku": "egg", "item": "egg", "qty": 1, "files": files, "fixtures": fixtures}
        result = tool.run(args, SimpleNamespace(testing=True))
        expected = {"expected_net": 1275, "goods_cost": goods, "storage": 30, "network_fee": 100, "shortfall": shortfall}
        values = result.get("margin") or {}
        out[error] = result.get("ok") is False and result.get("error") == error and all(values.get(k) == v for k, v in expected.items())
    return out


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit"))
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("quote_tool", sys.argv[1])
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    print(json.dumps(replay(tool)))
