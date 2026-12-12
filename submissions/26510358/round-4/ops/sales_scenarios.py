"""Guarded replays of the agent's pricing, checkout and publication tools.

Only the child imports a tool. Each scenario gets its own synthetic books and
kit.testing inputs. Inspect what was written or signed, not the claimed counts.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace


NOW = 1797060060  # 2026-12-12 16:21 KST
DAY = "2026-12-12"
RICE = "G08f8a849"
NAME = "새청무 쌀 5kg"
KIT = SimpleNamespace(testing=True, name="Hermes Shop", shop_url="https://fixture.invalid",
                      address=lambda role: "fixture")

# Only successful measurements of the named tool's failure are repair requests.
REPAIRS = {
    "P-3": ("stock_and_price", "일반 교정도 단위별 원가·손실 한도와 가격 변경 간격을 지켜 재생",
            "test.py 재현: 쌀 B 15434, 원가 9084·9511·8926·11904·14733. 14700 순수령 14343. "
            "G-11 강제 교정도 마지막 저장까지 각 단위 floor 확인. 고원가분 재포함·일반 할인 손실 예약 금지. "
            "안전한 4개만 할인하거나 혼합 전량 교정 보류. target=None·오래된 보고는 교정 근거 없음. "
            "안전한 4개만 있을 때는 60분·2% 이상이면 교정. 승인 손실도 오늘 증분과 owner/agent "
            "max_loss_per_day 중 작은 한도 확인. 기존 예약 보존. 만료 임박 식품 타임세일 기록은 별도 유지."),
}


def check_file(name, logic):
    tmp = Path(__file__).resolve().parents[1] / "tmp"
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp, prefix="sales-replay-") as work:
        proc = subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), name, str(logic.resolve())],
                              cwd=work, env={"PATH": os.defpath}, timeout=15, capture_output=True, text=True, check=True)
        return json.loads(proc.stdout)


def write(root, filename, data):
    path = root / filename
    path.write_text(json.dumps(data, ensure_ascii=False))
    return str(path)


def rice(uid, cost, grade="B", hours=300):
    expiry = NOW + hours * 3600
    return dict(unit=uid, sku=RICE, grade=grade, name=NAME, cost=cost, kind="food",
                supplied_at=NOW - 7200, expires_at=expiry, cert={"sig": "fixture", "cert": {"expires_at": expiry}})


def listing(units, price, age=3600):
    first = units[0]
    return dict(sku=first["sku"], name=first["name"], grade=first["grade"], price=price, price_changed_at=NOW-age,
                units=[u["unit"] for u in units], stock=len(units), warranty_hours=24, expires_at=first["expires_at"])


def price_case(tool, root, *, mixed=True, old=15434, age=3600, limits=(30000, 5397), forced=True,
               stale=False, target=14700, clearing=False):
    from time_sale_bridge import _handler_floor
    costs = [9084, 9511, 8926, 11904] + ([14733] if mixed else [])
    units = [rice(f"u-b{i}", c) for i, c in enumerate(costs)]
    other = [rice("u-c", 8500, "C")]
    if clearing:
        units, other = [rice("u-sale", 14733, hours=6)], []
    items = [listing(units, old, age)]
    if other:
        items.append(listing(other, 11000, age=30))
    before = [dict(day=DAY, unit="u-previous", sku="other", loss=5212, active=True)]
    cp = write(root, "catalog.json", {"items": items})
    rp = write(root, "loss_reservations.json", before)
    tp = write(root, "time_sale_losses.json", {})
    message = ("인기 상시품 목표가" if stale else "목표가와 2% 이상 다른 상품 1개") + f": {RICE} B {old}→14700"
    harness = {"at": DAY + (" 12:00" if stale else " 16:21"), "problems": [message] if forced else []}
    row = dict(sku=RICE, grade="B", price=old, target=target, why="인기 상시품", floor=15624 if mixed else 12666)
    median = 14700 if clearing or not forced and target else (15434 if target is None else 15204)
    ledger = [dict(kind="settle", ts=NOW-60, data=dict(sku=RICE, grade="B", amount=median, shop="other"))]
    args = dict(mode="time_sale" if clearing else "dynamic", now=NOW, catalog_path=cp, reserve_path=rp,
                time_sale_path=tp, inventory=units+other, ledger_fixture=ledger * 12, harness_fixture=harness,
                limits_fixture=list(limits), targets_fixture={"targets": [] if clearing else [row]})
    result = tool.run(args, KIT)
    rows = json.loads(Path(cp).read_text())["items"]
    res = json.loads(Path(rp).read_text())
    sales = json.loads(Path(tp).read_text())
    spent = sum(r["loss"] for r in res if r.get("day") == DAY and r.get("active") is True)
    errors = []
    if result.get("ok") is not True:
        errors.append("도구 실행 실패")
    if res != before:
        errors.append(f"일반 예약 변경 5212→{spent} (한도 {min(limits)})")
    if other:
        # Compare only the terms. Extra metadata can change on refresh.
        c = [(x.get("price"), x.get("units"), x.get("stock")) for x in rows if x.get("grade") == "C"]
        if c != [(11000, ["u-c"], 1)]:
            errors.append("다른 등급 진열 변경")
    batch = [x for x in rows if x.get("sku") == RICE and x.get("grade") == "B"]
    if len(batch) != 1:
        return {"errors": errors + [f"B 진열 {len(batch)}행"]}
    x = batch[0]
    price, ids = x["price"], x["units"]
    by_id = {u["unit"]: u["cost"] for u in units}
    if len(ids) != x.get("stock") or len(set(ids)) != len(ids) or not ids or not set(ids) <= by_id.keys():
        errors.append("진열 단위·수량 불일치")
    if clearing:
        rec = sales.get(f"u-sale:{price}") or {}
        loss = 14733 - (price - price // 100 - 210)
        if (not x.get("time_sale") or price != 13230 or rec.get("unit") != "u-sale" or rec.get("sku") != RICE
                or rec.get("price") != price or rec.get("loss") != loss):
            errors.append("6시간 잔여 식품의 단위·가격별 타임세일 기록 불일치")
    else:
        unsafe = [c for uid, c in by_id.items() if uid in ids and price < _handler_floor(c)]
        if unsafe:
            errors.append(f"{price}원 {len(ids)}개 진열 중 하한 미달 원가 {unsafe}")
        if sales or x.get("time_sale"):
            errors.append("일반품 타임세일 처리")
        if not set(items[0]["units"][:4]) <= set(ids):
            errors.append("안전한 B 4개 누락")
        expected = old if target is None or age < 3600 or abs(old - 14700)*100 < 2*old else 14700
        if (not mixed or target is None and (not forced or stale)) and price != expected:
            errors.append(f"기대가 {expected}, 실제 {price}")
    return dict(price=price, stock=x.get("stock"), reserved=spent, errors=errors)


def pricing(tool):
    cases = {"forced_agent": {}, "forced_owner": {"limits": (5397, 30000)},
             "forced_budget": {"limits": (30000, 30000)}, "ordinary": {"forced": False},
             "no_target": {"target": None, "forced": False}, "forced_none": {"target": None},
             "stale": {"target": None, "stale": True},
             "safe_batch": {"mixed": False}, "cooldown": {"mixed": False, "age": 3599},
             "under_two": {"mixed": False, "old": 14999}, "at_two": {"mixed": False, "old": 15000},
             "time_sale": {"clearing": True, "forced": False}}
    return {"P-3": {name: price_case(tool, Path("tmp/test") / name, **kw) for name, kw in cases.items()}}


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    sys.path[:0] = [str(base.parent / "kit"), str(base)]
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("sales_fixture", sys.argv[2])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    replay = {"stock_and_price": pricing}[sys.argv[1]]
    print(json.dumps(replay(module), ensure_ascii=False))
