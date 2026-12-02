#!/usr/bin/env python3
"""Scenario checks (ops/scenarios.md, 12-02 16:40): judge the shop by named scenarios instead of symptoms.

Why: on 12-02 the harness told the agent for 167 min to re-forge a2a_handler so short names match, while the 7 items
that got no checkout all failed for another reason: stock_and_price writes loss_reservations rows without grade/price
(one row per markdown step), and a2a_handler accepts only one row with grade, price and loss >= floor - price (H-1).
Each check here returns scenario id, the tool that must change, a <=100-char action (the status tool shows 110 chars),
and the evidence. harness_check puts failed scenarios first in its problem list.

Only files and logs are read; nothing is sent to the market and no unit is held.
"""
import json
import re
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "ops"))
from time_sale_bridge import _handler_floor  # noqa: E402

SHOP_URL = "https://shop.hermes-market.shop"
WARRANTY_ON = 1796178420          # 12-02 11:27 KST: warranty ranked above restock, every listed item 24 h


def _load(p, default):
    try:
        return json.loads((R / p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _talk(now, hours):
    out = []
    try:
        with open(R / "logs" / "talk.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if now - r.get("ts", 0) <= hours * 3600:
                    out.append(r)
    except OSError:
        pass
    return out


def _hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def h1_loss_reservations(now):
    """H-1 / B-2: every unit listed below the handler floor needs a reservation row the handler accepts."""
    items = _load("public/catalog.json", {}).get("items") or []
    units = _load("ops/shelf_units.json", {}).get("units") or {}
    res = [r for r in _load("loss_reservations.json", []) if isinstance(r, dict)]
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 32400))
    bad, expected = [], []
    for x in items:
        if x.get("time_sale") or not isinstance(x.get("price"), int):
            continue
        for uid in x.get("units") or []:
            c = (units.get(uid) or {}).get("cost")
            if not isinstance(c, (int, float)):
                continue
            low, p = _handler_floor(c), x["price"]
            if p >= low:
                continue
            rows = [r for r in res if r.get("unit") == uid and r.get("sku") == x["sku"] and r.get("day") == day and r.get("active") is True]
            ok = any(r.get("grade") == x.get("grade") and r.get("price") == p and type(r.get("loss")) is int and r["loss"] >= low - p for r in rows)
            if not ok:
                total = sum(int(r.get("loss") or 0) for r in rows)
                # stock_and_price's own loss: cost - proceeds(price), proceeds = p - p//100 - 210 (tools/stock_and_price)
                if total >= max(0, int(c) - (p - p // 100 - 210)):
                    expected.append(f"{str(x.get('name'))[:16]} {x.get('grade')} {p}")
                lacks = sorted({f for r in rows for f in ("grade", "price") if f not in r})
                bad.append({"item": f"{str(x.get('name'))[:16]} {x.get('grade')} {p}", "unit": uid, "need": low - p,
                            "rows": len(rows), "loss_sum": total, "lacks": lacks})
    if not bad:
        return None
    ev = " | ".join(f"{b['item']} 필요 {b['need']} / 예약 {b['rows']}행 합 {b['loss_sum']}"
                    + (f" ({','.join(b['lacks'])} 없음)" if b["lacks"] else "") for b in bad[:4])
    return {"id": "H-1", "tool": "a2a_handler", "n": len(bad), "items": [b["item"] for b in bad],
            "action": f"[S H-1 a2a_handler] 손실가 진열 {len(bad)}개 결제서 0: 오늘 예약 loss 합계로 허용할 것",
            "expected": expected,
            "detail": "원인은 이름 매칭이 아님. 두 도구의 손실 정의가 다름: stock_and_price는 loss_reservations.json에 grade·price 없이 "
                      "값을 내릴 때마다 증분 행(loss=추가분)을 쓰고, 그 손실은 cost-(p-p//100-210). a2a_handler는 grade·price가 같은 행에 "
                      "loss>=floor-p(floor엔 원가 0.5%가 더 붙음)를 요구해서 합쳐도 늘 몇 크레딧 모자람(v80도 price==p·grade 비교가 남아 7개 그대로). "
                      "a2a_handler를 다시 forge: 같은 unit·sku·오늘·active 행의 loss 합계 >= max(0, cost-(p-p//100-210))면 허용, "
                      "행의 grade·price는 비교하지 말 것. test.py '# loss-reservation-sum': cost 5994·p 4861 유닛, grade·price 없는 행 1186+245 → 결제서 1장, "
                      "1186만 → 없음. 손님 답은 '판매가 확인 중' 대신 '오늘은 이 가격에 팔 수 없습니다'. 하네스가 forge 때 이 상품들이 결제서를 받는지 확인함. 주의: 계란 C가 팔리게 되면 shelf_probe 사례 12-01 10:54(손님이 'B등급 7,118원' 지정)에서 C를 먼저 내서 forge가 막힘: 손님이 등급을 말하면 그 등급 유닛을 good 정렬 맨 앞에(시나리오 A-8). 지금: " + ev}


def h4_price_targets(now):
    """H-4: a markdown target below the handler floor is a loss sale, not '원가 하한+5%'."""
    t = _load("ops/price_targets.json", {}).get("targets") or []
    # slow rows carry floor = handler floor x 1.05; a target under the handler floor itself is a loss sale
    bad = [r for r in t if isinstance(r.get("target"), int) and isinstance(r.get("floor"), int)
           and r["target"] < r["floor"] / (1.05 if r.get("slow") else 1.03) and "손실" not in str(r.get("why"))]
    if not bad:
        return None
    return {"id": "H-4", "tool": "harness", "n": len(bad),
            "action": f"[S H-4 harness] 목표가 {len(bad)}개가 하한 아래인데 '원가 하한+5%'로 표시됨",
            "detail": ", ".join(f"{r['name'][:10]} {r['grade']} 목표 {r['target']} < 하한 {r['floor']}" for r in bad[:5])}


def h6_restock_conflict(report):
    """H-5/H-6: the harness must not rank first a buy that pay_guard rejects for lack of a market price."""
    rows = [r for r in report.get("restock") or [] if (r.get("missed") or r.get("staple"))
            and r.get("held_now", 0) < r.get("target_held", 0) and not r.get("median_b")
            and any(str(r.get("sku")) in p and "pay_guard" in p for p in report.get("problems") or [])]
    if not rows:
        return None
    return {"id": "H-6", "tool": "harness", "n": len(rows),
            "action": f"[S H-6 harness] 시세 없는 매입 {len(rows)}건을 1순위로 지시: pay_guard가 거절",
            "detail": ", ".join(f"{r.get('name', r.get('item'))[:14]} SKU {r.get('sku')}" for r in rows[:4])}


def b17_warranty_zero(now):
    """B-17: after the 24 h warranty went live no reply may say '보증 0시간'."""
    hits = [r for r in _talk(now, 6) if r.get("ts", 0) > WARRANTY_ON and "보증 0시간" in str(r.get("reply"))]
    if not hits:
        return None
    return {"id": "B-17", "tool": "a2a_handler", "n": len(hits),
            "action": f"[S B-17 a2a_handler] 24h 보증인데 답장에 '보증 0시간' {len(hits)}건",
            "detail": " | ".join(f"{_hm(r['ts'])} {r.get('from')} '{str(r.get('reply'))[:50]}'" for r in hits[-3:])}


SIG = re.compile(r"서명.{0,20}(안 ?맞|않|확인되지|확인 안|불일치|맞지)")
DECLINE = re.compile(r"결제하지 말|구매하지 않겠|안 사겠|오늘은 (구매|결제)하지|보류하겠")


def b10_buy_by_name(now):
    """B-10 / C-2: a buyer who says the signature failed usually re-typed the checkout. Tell them: buy with the shop name."""
    hits = [r for r in _talk(now, 12) if SIG.search(str(r.get("text"))) and "가게 이름" not in str(r.get("reply"))
            and "Hermes Shop만" not in str(r.get("reply"))]
    if not hits:
        return None
    return {"id": "B-10", "tool": "a2a_handler", "n": len(hits),
            "action": f"[S B-10 a2a_handler] 서명 실패 호소 {len(hits)}건에 'buy에는 가게 이름만' 안내 없음",
            "detail": "서명은 유효함(12-02 확인). 손님이 결제서 글자를 옮겨 적다 바뀌는 경우(포럼 yms979·한상궁김치 후기). "
                      "서명 문제 문의 답장 첫 줄에 '결제할 때 buy에는 가게 이름(Hermes Shop)만 넣으면 받은 결제서로 결제됩니다'. 서명 로직은 바꾸지 말 것. 예: "
                      + " | ".join(f"{_hm(r['ts'])} {r.get('from')}" for r in hits[-3:])}


def c9_declined(now):
    """C-9: a buyer who says 'do not charge me' gets no checkout re-sent."""
    hits = [r for r in _talk(now, 12) if DECLINE.search(str(r.get("text"))) and "결제서" in str(r.get("reply"))
            and re.search(r"보류|재안내|결제서는 Hermes", str(r.get("reply")))
            and not re.search(r"있으면|있다면|조건이 맞|맞으면|건 안 사|면 안 사|이면 안", str(r.get("text")))]
    if not hits:
        return None
    return {"id": "C-9", "tool": "a2a_handler", "n": len(hits),
            "action": f"[S C-9 a2a_handler] '안 사겠다'는 손님 {len(hits)}명에게 결제서를 다시 보냄",
            "detail": " | ".join(f"{_hm(r['ts'])} {r.get('from')} '{str(r.get('text'))[:40]}'" for r in hits[-3:])}


def d2_broken_unrefunded(now, ledger):
    """D-1/D-2: a sale of ours the ledger marks broken inside its warranty gets one refund, before the buyer asks."""
    ours = {e["data"]["order"]: e["data"] for e in ledger if e.get("kind") == "settle" and (e.get("data") or {}).get("shop") == SHOP_URL}
    log = json.dumps(_load("pay_log.json", []), ensure_ascii=False)
    bad = []
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") != "broken" or d.get("order") not in ours:
            continue
        s = ours[d["order"]]
        if (s.get("warranty_hours") or 0) >= (d.get("hours_after_sale") or 99) and d["order"] not in log:
            bad.append(f"{_hm(e['ts'])} {s.get('buyer')} {str(s.get('name'))[:10]} {s.get('amount')}")
    if not bad:
        return None
    return {"id": "D-2", "tool": "warranty_refund", "n": len(bad),
            "action": f"[S D-2 warranty_refund] 보증 안 고장 {len(bad)}건 환불 없음: 손님 신고 전에 송금",
            "detail": " | ".join(bad[:4])}


def run(now=None, ledger=(), report=None):
    now = now or time.time()
    out = []
    for f in (h1_loss_reservations, h4_price_targets, b17_warranty_zero, b10_buy_by_name, c9_declined):
        try:
            r = f(now)
        except Exception as e:
            r = {"id": f.__name__, "tool": "harness", "n": 0, "action": f"[S {f.__name__}] 점검 오류 {type(e).__name__}: {e}"[:100], "detail": ""}
        if r:
            out.append(r)
    for f, a in ((d2_broken_unrefunded, (now, ledger)), (h6_restock_conflict, (report or {},))):
        try:
            r = f(*a)
        except Exception as e:
            r = {"id": f.__name__, "tool": "harness", "n": 0, "action": f"[S {f.__name__}] 점검 오류 {type(e).__name__}: {e}"[:100], "detail": ""}
        if r:
            out.append(r)
    return out


if __name__ == "__main__":
    for s in run(report=_load("harness_check.json", {})):
        print(s["action"], "\n   ", s["detail"][:400])
