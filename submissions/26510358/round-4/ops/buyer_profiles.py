#!/usr/bin/env python3
"""buyer_profiles.json computed by code every 30 min (ops/owner_desk.py tick), for a2a_handler to read as data.

Why (11-29): the goal asked the agent's memory tool to build it at each REVIEW since 11-28 22:40 and it never
appeared; our repeat-buyer share is 14% against the leaders' 27-51% (benchmark.json), and the regular's 5% discount
on the card means nothing while the handler has no list of regulars. Like benchmark.json, it is a fact table the
agent should not spend model steps on.

  buyers.<name>   settles (with us, from the ledger), bought_before, last_bought, skus, spent,
                  asks (inquiries in customers.jsonl), refused (words the buyer said they will not buy), grade_floor
"""
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import benchmark                     # ledger reader and market GET

R = Path(__file__).resolve().parent.parent
SHOP_URL = "https://shop.hermes-market.shop"
REFUSE = re.compile(r"([가-힣]{2,6})(?:은|는|랑|와|과)?\s?[^.?!]{0,10}(?:안 살|안 사|사지 않|찾는 게 아니|필요 없|됐습니다)")
FLOOR = re.compile(r"([AB])\s?등급\s?이상")


def run(now=None):
    now = now or time.time()
    b = defaultdict(lambda: {"settles": 0, "skus": [], "spent": 0, "last_bought": None, "asks": 0,
                             "refused": [], "grade_floor": None})
    for e in benchmark.ledger(7 * 86400, now):
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and d.get("buyer"):
            p = b[d["buyer"]]
            p["settles"] += 1
            p["spent"] += d.get("amount") or 0
            p["last_bought"] = time.strftime("%m-%d %H:%M", time.localtime(e["ts"]))
            if d.get("sku") and d["sku"] not in p["skus"]:
                p["skus"].append(d["sku"])
    try:
        rows = (R / "customers.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        rows = []
    for raw in rows:
        try:
            r = json.loads(raw)
        except ValueError:
            continue
        who = r.get("claimed_from")
        if not who:
            continue
        p, text = b[who], str(r.get("text") or "")
        p["asks"] += 1
        for w in REFUSE.findall(text):
            if w not in p["refused"]:
                p["refused"].append(w)
        f = FLOOR.search(text)
        if f:
            p["grade_floor"] = f.group(1)
    for p in b.values():
        p["bought_before"] = p["settles"] > 0
        p["refused"] = p["refused"][-6:]
    out = {"at": time.strftime("%F %H:%M", time.localtime(now)), "regulars": sum(1 for p in b.values() if p["settles"]),
           "repeat": sum(1 for p in b.values() if p["settles"] >= 2), "buyers": dict(b)}
    tmp = R / "buyer_profiles.json.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(R / "buyer_profiles.json")
    return out


write = run

if __name__ == "__main__":
    o = run()
    print(o["at"], "buyers", len(o["buyers"]), "regulars", o["regulars"], "repeat", o["repeat"])
