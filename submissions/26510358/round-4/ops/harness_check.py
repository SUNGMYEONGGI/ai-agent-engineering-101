#!/usr/bin/env python3
"""Harness checks the model cannot skip: measured by code every 5 minutes (ops/owner_desk.py tick) and written to
harness_check.json, which the agent reads at REVIEW (recall) and the owner's app shows.

Why (11-27): the agent's own "tool fails" count stayed 0 while a2a_handler called eggs we held missing, sent
checkouts for units sold minutes before, and grew into a 34-version exec chain. These checks look at what customers
got, not at whether code raised.

  replies      last 2 h of customers.jsonl: inquiries, replies with no checkout, empty "상품명을 알려" replies,
               checkouts naming a unit the ledger shows sold or expired before the reply
  tools        exec/.deprecated chains, kit.pay outside pay_guard, forges per tool in 24 h
  memory       notes.md size (the prompt shows only its last 3,000 characters)
  restock      what customers asked for and we lacked (wanted.jsonl, 24 h) against the market: settles and median
               price (12 h ledger), wholesale unit cost paid by shops, our net margin after fees, our expiries
"""
import math
import json
import re
import statistics
import sys
import tempfile
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DRY = "--dry" in sys.argv     # 12-04: dry run writes no side files (price_uplift.json)
MARKET = "https://market.ourolabs.ai"
SHOP_URL = "https://shop.hermes-market.shop"
SHOP_NAME = "Hermes Shop"


def lines(p):
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=15) as r:
        return json.loads(r.read())


def ledger_since(seconds, now, fetch=None):
    """Read through the time boundary at a fixed market head, even on a busy day."""
    fetch = fetch or get
    head = fetch("/api/ledger?after=-1")
    if not head:
        return []
    end = head[-1]["seq"]
    chunks = []
    cutoff = now - seconds
    while end > 0:
        start = max(0, end - 500)
        cursor = start
        chunk = []
        while cursor < end:
            page = fetch(f"/api/ledger?after={cursor}")
            rows = [event for event in page if event["seq"] <= end]
            if not rows or any(event["seq"] != cursor + n for n, event in enumerate(rows, 1)):
                raise ValueError(f"공개 원장 구간 누락 (seq {cursor + 1})")
            chunk.extend(rows)
            cursor = rows[-1]["seq"]
        chunks.append([event for event in chunk if event["ts"] >= cutoff])
        if chunk[0]["ts"] < cutoff:
            break
        end = start
    return [event for chunk in reversed(chunks) for event in chunk]


def jwt_body(tok):
    import base64
    try:
        b = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except (IndexError, ValueError, AttributeError):
        return {}


def registered_shop():
    """Public registration supplies inventory counts and the checkout verification address."""
    try:
        return next(x for x in get("/api/shops")["shops"] if x.get("name") == SHOP_NAME)
    except (StopIteration, KeyError, OSError, ValueError):
        return {}


def stocked_names(catalog, shop=None):
    me = registered_shop() if shop is None else shop
    names = {x["sku"]: x.get("name", "") for x in catalog}
    return [names.get(s, "") for s, n in (me.get("stock") or {}).items() if n]


MISSING = re.compile(r"([가-힣A-Za-z0-9]{1,12})(?:\s*[ABC]등급)?(?:은\(는\)|은|는)?\s*없습니다")


EMPTY = ("원하시는 상품명", "요청을 정확히 확인하지 못했습니다")


def reply_of(r):
    """(reply text, checkouts) from a customers.jsonl row; a2a_handler changed its log format at v40
    (reply as a string plus response_data) from v11-v34 (reply as {reply, data})."""
    rep = r.get("reply")
    if isinstance(rep, dict):
        data = rep.get("data") if isinstance(rep.get("data"), dict) else {}
        return str(rep.get("reply") or ""), data.get("checkouts") or []
    data = r.get("response_data") if isinstance(r.get("response_data"), dict) else {}
    return str(rep or r.get("you") or ""), data.get("checkouts") or []


def clock_skew():
    """Seconds our clock runs ahead of the market's (11-29: +155 s, this machine's NTP is not synchronized).
    Checkout iat and customers.jsonl times are ours, ledger times are the market's, so compare after subtracting this."""
    try:
        req = urllib.request.Request(MARKET + "/api/board", method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as r:
            import email.utils
            return time.time() - email.utils.parsedate_to_datetime(r.headers["date"]).timestamp()
    except Exception:
        return 0.0


def handler_forged_at():
    try:
        return float(json.loads((R / "tools/a2a_handler/forge.json").read_text(encoding="utf-8")).get("forged_at") or 0)
    except (OSError, ValueError):
        return 0.0


def tokens_today(now):
    """Tokens the shim logged since local midnight, and the owner's daily cap (11-29: the agent burned 44M by 10:30
    because WORK MODE kept it awake every 1-2 min all night on a problem the last forge had already addressed)."""
    day, used = time.strftime("%F", time.localtime(now)), 0
    for r in lines(R / "logs/llm-shim.jsonl"):
        if time.strftime("%F", time.localtime(float(r.get("ts") or 0))) == day:
            used += (r.get("usage") or {}).get("total_tokens") or 0
    try:
        cap = int(json.loads((R / "owner_limits.json").read_text(encoding="utf-8")).get("daily_tokens") or 0)
    except (OSError, ValueError):
        cap = 0
    return {"used": used, "cap": cap, "pct": round(100 * used / cap) if cap else None}


def replies(now, ledger, held=(), skew=None):
    """Only replies written after a2a_handler's latest forge count as problems (older ones were made by code that no
    longer runs; they show up as before_forge so the agent can judge its fix, without holding it in WORK MODE)."""
    since = max(now - 7200, handler_forged_at())
    old = sum(1 for r in lines(R / "customers.jsonl") if now - 7200 < (r.get("at") or r.get("ts") or 0) <= since)
    gone = {}
    skew = clock_skew() if skew is None else skew
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and d.get("unit"):
            gone[d["unit"]] = (e["ts"], d.get("buyer"))
        if e.get("kind") == "expire" and d.get("shop") == SHOP_NAME:
            for u in d.get("units") or []:
                gone[u] = (e["ts"], None)
    c, stale = Counter(), []
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        if t <= since:
            continue
        text, cos = reply_of(r)
        c["inquiries"] += 1
        c["no_checkout"] += not cos
        c["empty_reply"] += any(x in text for x in EMPTY)
        c["said_on_hold"] += "판매가를 확인 중" in text   # v45 dropped "보류 중이거나" (11-30)
        c["posted_price_refused"] += "최저 판매가는" in text
        q = str(r.get("text") or "")
        floor = re.search(r"([AB])\s?등급\s?이상", q)
        for co in cos:
            g = str((co or {}).get("grade") or jwt_body((co or {}).get("checkout_jwt", "")).get("grade") or "")
            if floor and g and g > floor.group(1):
                c["below_asked_grade"] += 1
                stale.append({"at": time.strftime("%H:%M", time.localtime(t)), "asked": floor.group(0), "sent": g})
            for ex in re.findall(r"([ABC])\s?등급\s?(?:은|는)?\s?(?:제외|말고|빼고|안\s?사)", q):
                if g == ex:
                    c["excluded_grade_sent"] += 1
        refused = re.findall(r"([가-힣]{2,4})(?:랑|와|과|은|는)?\s?[^.?!]{0,12}(?:안 살|사지 않|찾는 게 아니|필요 없)", q)
        if refused and any(any(w in str((co or {}).get("name") or "") for w in refused) for co in cos):
            c["refused_item_sent"] += 1
        for m in MISSING.finditer(text):
            k = m.group(1)
            if len(k) >= 2 and any(k in n for n in held):
                c["said_missing_but_stocked"] += 1
                stale.append({"at": time.strftime("%H:%M", time.localtime(t)), "said_missing": k})
        for co in cos:
            body = jwt_body(co.get("checkout_jwt", "")) if isinstance(co, dict) else {}
            u = body.get("unit")
            if not (isinstance(co, dict) and co.get("checkout_jwt")):
                c["unsigned_checkout"] += 1
            elif "claim" not in body:          # week-14: the customer's receipt shows "the shop had said grade X" only from the JWT claim
                c["no_claim"] += 1
            elif body.get("claim") not in ("A", "B", "C") or (co.get("grade") in ("A", "B", "C") and body["claim"] != co["grade"]):
                c["bad_claim"] += 1
            if u in gone and gone[u][0] < t - skew - 5 and gone[u][1] != r.get("claimed_from"):
                stale.append({"at": time.strftime("%H:%M", time.localtime(t)), "unit": u})
    c["checkout_for_gone_unit"] = sum(1 for x in stale if "unit" in x)
    return {**c, **dup_checkouts(now, since), "examples": stale[-3:], "before_forge": old, "clock_skew_s": round(skew),
            "handler_forged": time.strftime("%H:%M", time.localtime(since)) if since > now - 7200 else None}


QTY = re.compile(r"(?:[2-9]|두|세|네|다섯)\s?(?:개|팩|봉|병|통|묶음|세트)|개씩|여러\s?개")
SIG_COMPLAINT = re.compile(r"서명[^.?!]{0,20}(?:확인[이가]? ?안|확인되지|맞지 않|아니)")


def dup_checkouts(now, since):
    """12-01 17:39-17:56: a one-unit ask for 크리넥스 got two checkouts (two units of the same SKU, the reply line
    printed twice); three buyers refused with "결제서 두 개 중 하나는 가게 지갑 서명이 아니다" and left, and no
    reply with two same-SKU checkouts settled all day (every signature checked out valid: the buyer matches ONE
    agreed checkout, the second reads as a forgery). Counts same-SKU duplicates when the ask names no quantity."""
    out = {"dup_checkout": 0, "dup_checkout_24h": 0, "sig_complaint": 0, "dup_examples": []}
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        if t <= now - 86400:
            continue
        q = str(r.get("text") or "")
        out["sig_complaint"] += t > since and bool(SIG_COMPLAINT.search(q))
        _, cos = reply_of(r)
        skus = Counter(str((co or {}).get("sku") or jwt_body((co or {}).get("checkout_jwt", "")).get("item") or "")
                       for co in cos if isinstance(co, dict))
        if any(n > 1 for k, n in skus.items() if k) and not QTY.search(q):
            out["dup_checkout_24h"] += 1
            out["dup_checkout"] += t > since
            out["dup_examples"] = (out["dup_examples"] + [f"{time.strftime('%H:%M', time.localtime(t))} "
                                   f"{r.get('claimed_from') or ''} '{q[:30]}' → 같은 상품 결제서 {max(skus.values())}장"])[-3:]
    return out


NO_ALT = re.compile(r"대안|대신|대체|있어요|있습니다")
OFFER_LINE = re.compile(r"[ABC]\s*등급[^\n]{0,50}?\d[\d,]*\s*(?:원|크레딧|credits?)", re.I)


def reissue_and_substitute(now, since):
    """12-01 20:08 owner. (1) The same buyer asking again for the same SKU within an hour got a HIGHER price
    (12-01 09:24-09:45 쌀 9,715 -> 11,710, 13:40 9,715 -> 11,039): the buyer compares with the price we already told
    them. (2) Out-of-stock asks ended with '요청 조건에 맞는 재고가 없습니다' and no alternative (24 h: 23 replies,
    치약·칫솔·세제), though the 11-25 handler offered '현재 재고 대안'. Counts both since the handler's last forge and in 24 h."""
    out = {"reprice_up": 0, "reprice_up_24h": 0, "reprice_examples": [], "no_alt": 0, "no_alt_24h": 0, "no_alt_examples": []}
    first = {}
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        if t <= now - 86400 - 3600:
            continue
        text, cos = reply_of(r)
        q = str(r.get("text") or "")
        hm = time.strftime("%H:%M", time.localtime(t))
        for co in cos:
            if not isinstance(co, dict):
                continue
            b = jwt_body(co.get("checkout_jwt", ""))
            sku, price = co.get("sku") or b.get("item"), co.get("price") or b.get("price")
            k = (r.get("claimed_from"), sku)
            if k[0] and k in first and t - first[k][0] < 3600 and isinstance(price, (int, float)) and price > first[k][1] and t > now - 86400:
                out["reprice_up_24h"] += 1
                out["reprice_up"] += t > since
                out["reprice_examples"] = (out["reprice_examples"] + [f"{hm} {k[0]} {str(co.get('name') or sku)[:12]} {first[k][1]}→{price}"])[-3:]
            if isinstance(price, (int, float)) and (k not in first or t - first[k][0] >= 3600):
                first[k] = (t, price)
        if (t > now - 86400 and not cos and re.search(r"없습니다|없어요", text)
                and not NO_ALT.search(text) and not OFFER_LINE.search(text)):
            out["no_alt_24h"] += 1
            out["no_alt"] += t > since
            out["no_alt_examples"] = (out["no_alt_examples"] + [f"{hm} '{q[:28]}' → '{text[:30]}'"])[-3:]
    return out


def warranty_gap(now, ledger):
    """12-01 18:38 백승룡: "보증 조건이 있는 상품만 검토" got 크리넥스 with 0 h and left (he had bought it from us
    11-30 and it broke 2.04 h after the sale, no warranty). Market goods (no expiry) in 24 h: 33 of 49 settles carried a
    warranty (23 of them 72 h); 6 broke, all 2-5 h after the sale. Counts asks for a warranty that got 0 h, our goods
    on the shelf at 0 h, and the market's warranty share."""
    asks, lost = 0, []
    for r in lines(R / "customers.jsonl"):
        t = r.get("at") or r.get("ts") or 0
        q = str(r.get("text") or "")
        if t <= now - 86400 or "보증" not in q or not re.search(r"보증[^.?!]{0,15}(?:있는|조건|필요|만|원)", q):
            continue
        _, cos = reply_of(r)
        if not any(((co or {}).get("warranty_hours") or 0) > 0 for co in cos if isinstance(co, dict)):
            asks += 1
            lost.append(f"{time.strftime('%H:%M', time.localtime(t))} {r.get('claimed_from') or ''} '{q[:28]}'")
    goods = [e["data"] for e in ledger if e.get("kind") == "settle" and now - e.get("ts", 0) <= 86400
             and "expires_at" in (e.get("data") or {}) and e["data"]["expires_at"] is None]   # settles without the key are not goods
    with_w = sum(1 for d in goods if (d.get("warranty_hours") or 0) > 0)
    try:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        items = []
    zero = [str(i.get("name"))[:14] for i in items if not i.get("expires_at") and not (i.get("warranty_hours") or 0)]
    return {"asked_got_zero": asks, "examples": lost[-3:], "market_goods": len(goods), "market_with_warranty": with_w,
            "our_goods_zero": zero}


def tools(now):
    out = {"chains": [], "pay_outside_guard": [], "forges_24h": {}}
    for d in sorted((R / "tools").glob("*/logic.py")):
        src = d.read_text(encoding="utf-8", errors="replace")
        name = d.parent.name
        if re.search(r"\bexec\(|\.deprecated", src):
            out["chains"].append(name)
        if name not in ("pay_guard", "warranty_refund") and re.search(r"kit\.pay\(", src):   # 12-01 20:55 owner: refunds pay too
            out["pay_outside_guard"].append(name)
    n = Counter(r.get("tool") for r in lines(R / "logs" / "forge.jsonl") if now - (r.get("ts") or 0) <= 86400)
    out["forges_24h"] = dict(n.most_common(6))
    return out


from pack_demand import KEYS, MISS_WORDS


HERO_N, HERO_HOLD = 5, 4     # 11-30 owner: copy the leaders' never-out-of-stock top 5
FRESH = ("계란", "두부", "취나물", "시금치", "김치", "우유", "콩나물", "돼지고기", "삼겹살", "고등어", "과일", "빵")


NONE_SAID = ("없습니다", "재고 없음", "재고가 없", "조건에 맞는 재고", "준비되지", "없어요")
STAPLE_N = 10     # 12-04 10:30: 6 -> 10, leaders hold 13 of the top 15


def shim_off(now):
    """12-01 13:09: with LLM=market the kit calls the market's model desk directly, so the shim's edit-forge expansion
    and stub guard are gone; an edit-style forge of a2a_handler (36,000 chars) became a 2-line 'defer' stub. True when
    the shim has logged no model call for 20 minutes."""
    try:        # the systemd unit says which model the kit uses (ops/run_server.sh bakes LLM= into it)
        return 'Environment="LLM=market"' in (Path.home() / ".config/systemd/user/shop-kit.service").read_text(encoding="utf-8")
    except OSError:
        return False


def sold_recent(now, ledger, hours=48):
    """12-01 14:40 owner (stop the bleeding): SKUs WE sold in the last 48 h. Only these are restocked; new-item trial
    buys stopped after 그릭요거트 4 units (24,390) bought 13:03-13:25 sat unsold while the rank fell 21 -> 30.
    The 24 h ledger is extended with ops/our_sales.json (sku -> last sale ts)."""
    p = R / "ops" / "our_sales.json"
    try:
        seen = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and d.get("sku"):
            seen[d["sku"]] = max(float(seen.get(d["sku"], 0)), e["ts"])
    try:
        p.write_text(json.dumps(seen), encoding="utf-8")
    except OSError:
        pass
    return {k for k, t in seen.items() if now - float(t) <= hours * 3600}


LEAD_ALIASES = {"달걀": "계란", "둥굴레": "둥굴레차", "휴지": "크리넥스", "티슈": "크리넥스"}
PACK_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l|롤|팩|구|병|매|개)(?![a-z])", re.I)


def pack_sizes(text):
    units = {"kg": ("g", 1000), "l": ("ml", 1000)}
    sizes = set()
    for qty, unit in PACK_SIZE.findall(text.lower()):
        base, scale = units.get(unit, (unit, 1))
        sizes.add((float(qty) * scale, base))
    return sizes


BUYER_UNMET_RE = re.compile(r"없다|없었|없네|품절|찾고|찾았|찾는|못\s*샀|허탕|헷갈|찜찜|보류|아쉽|기한.{0,8}(?:짧|오늘|임박)|비싸")
BUYER_DONE_RE = re.compile(r"(?:이미|방금)\s*(?:샀|구매했)|잘\s*샀어요|만족했")


def _extract_uncached_buyer_items(text):
    """Deterministic fallback for fresh buyer posts not yet in demand_signal's LLM cache.
    Only extracts items from clauses expressing unmet demand or competitor dissatisfaction,
    never from clauses where the buyer already bought and is satisfied."""
    import village_radar as vr
    out = []
    for clause in re.split(r"[.!?。\n]+(?!\d)", text):
        cl = clause.strip()
        if not cl or not BUYER_UNMET_RE.search(cl):
            continue
        if BUYER_DONE_RE.search(cl) and not re.search(r"찜찜|헷갈|아쉽|없|못\s*샀|보류", cl):
            continue
        for label, rx, cat_words in vr.INTENT_RULES:
            if rx.search(cl):
                for cw in cat_words:
                    if cw not in out:
                        out.append(cw)
    return out


def forum_leads(now, items, window=1800):   # 23:30: 2700 -> 1800, threads of 21:41/21:50 were refused as gone
    """12-01 15:20 owner ('손님 유입이 너무 부족') + 12-11 Wave-3: fetch /api/forum?role=buyer&limit=80 directly
    (instead of shop-spam-heavy limit=200), prioritize replies==0 threads (zero competition), support fresh
    uncached buyer posts via deterministic clause matching, and yield a slot to card_writer after 2 consecutive
    forum_reply posts so our 155-char main ad is never starved."""
    def _as_list(f):
        return f if isinstance(f, list) else next((v for v in (f or {}).values() if isinstance(v, list)), [])
    try:
        buyer_posts = _as_list(get("/api/forum?role=buyer&limit=80"))
    except (OSError, ValueError):
        buyer_posts = []
    try:
        recent_posts = _as_list(get("/api/forum?limit=60"))
    except (OSError, ValueError):
        recent_posts = []
    if not buyer_posts and not recent_posts:
        return []
    merged = {}
    for p in recent_posts + buyer_posts:
        if isinstance(p, dict) and p.get("id") is not None:
            merged[p["id"]] = p
    posts = list(merged.values())
    # Slot fairness: if our shop's latest 2 posts within 12 min were both thread replies (no main ad), yield to card_writer
    our_recent = sorted(
        [p for p in posts if p.get("author") == SHOP_NAME and 0 <= now - float(p.get("ts") or 0) <= 720],
        key=lambda p: -float(p.get("ts") or 0),
    )
    if len(our_recent) >= 2 and all(p.get("thread") for p in our_recent[:2]):
        return []
    from demand_signal import read_cache
    from pack_demand import word_matches
    intents = read_cache()
    answered = {p.get("thread") for p in posts if p.get("author") == SHOP_NAME and p.get("thread")}
    reply_counts = Counter(p.get("thread") for p in posts if p.get("thread"))
    out = []
    for p in posts:
        if p.get("role") != "buyer" or now - float(p.get("ts") or 0) > window or p.get("id") in answered:
            continue
        t = str(p.get("text") or "")
        if SHOP_NAME in t:
            continue                     # a post about us is answered by talking to that buyer, not by a pitch
        pid = p.get("id")
        cand_words = []
        if pid in intents:
            cached = intents.get(pid) or {}
            if cached.get("src") != "llm":
                continue                 # the keyword fallback gives every item in a post the same outcome
            by_item = defaultdict(set)
            for entry in cached.get("items") or []:
                if isinstance(entry, dict) and entry.get("item"):
                    by_item[str(entry["item"])].add(entry.get("outcome"))
            for word, outcomes in by_item.items():
                if outcomes <= {"looking", "out_of_stock"}:
                    cand_words.append((word, LEAD_ALIASES.get(word, word), False))
        else:
            for cw in _extract_uncached_buyer_items(t):
                cand_words.append((cw, LEAD_ALIASES.get(cw, cw), True))
        rc = int(p.get("reply_count") or len(p.get("replies") or []) or reply_counts.get(pid, 0))
        for word, n, is_uncached in cand_words:
            clauses = [s for s in re.split(r"[.!?。\n]+(?!\d)", t) if word in s or n in s]
            if not clauses and not is_uncached:
                continue
            scope = " ".join(clauses) if clauses else t
            asked = pack_sizes(scope)
            asked_grades = set(re.findall(r"([ABC])\s*등급", scope))
            # Prefer A/B stock for fresh uncached sniping so we never pitch stale C stock to dissatisfied buyers
            valid_grades = ("A", "B") if (is_uncached and not asked_grades) else ("A", "B", "C")
            have = sorted((x for x in items if word_matches(n, str(x.get("name"))) and x.get("units") and type(x.get("price")) is int
                           and x.get("grade") in valid_grades
                           and (not ACCESSORY.search(x["name"]) or ACCESSORY.search(n))
                           and asked <= pack_sizes(x["name"]) and (not asked_grades or x.get("grade") in asked_grades)),
                          key=lambda x: ("BAC".index(x["grade"]) if x.get("grade") in ("A", "B", "C") else 3, x["price"]))
            if have:
                x = have[0]
                exp_ts = x.get("expires_at")
                hrs = f" (남은 기한 약 {max(1, int((float(exp_ts) - now) / 3600))}시간)" if isinstance(exp_ts, (int, float)) and exp_ts > now else ""
                wh = recommended_warranty_hours(x, now)
                out.append({"thread": pid, "author": p.get("author"), "item": n, "text": t[:80],
                            "replies": rc, "ts": float(p.get("ts") or 0),
                            "offer": f"{str(p.get('author')).split('-')[0]}님, {x['name']} 필요하시면 Hermes Shop에 {x.get('grade')}등급 "
                                     f"{x['price']:,}크레딧{hrs}으로 있어요. 단골 5% 할인·{wh}시간 보증, 말씀만 하시면 바로 결제서 드릴게요."})
                break
    out.sort(key=lambda r: (r["replies"] > 0, -r["ts"]))
    return [{k: v for k, v in r.items() if k != "ts"} for r in out[:6]]


def short(name):
    import re as _re
    n = _re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", str(name))
    return " ".join(n.split()[:3])


def staples(now, ledger):
    """12-01 owner (top-3 benchmark): the market's best sellers of the last 24 h by SKU (food and daily goods, any shop).
    SUNGJINHO/아마-ZONE never run out of these; we held 3 eggs and no kimchi or mackerel. -> [(sku, name, settles_24h)]"""
    c, nm = Counter(), {}
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("sku") and now - e["ts"] <= 86400 and isinstance(d.get("amount"), int) \
                and d["amount"] < 50_000:
            c[d["sku"]] += 1
            nm.setdefault(d["sku"], str(d.get("name") or ""))
    return [(k, nm.get(k, ""), n) for k, n in c.most_common(STAPLE_N)]


ACCESSORY = re.compile(r"꽂이|거치대|걸이|홀더|케이스|정리대|보관함")


def buyer_requests(now):
    """Retain each buyer's product-specific pack terms until matching them to a SKU."""
    from pack_demand import item_phrases, pack_fits, specifies_pack
    direct, missed = defaultdict(dict), defaultdict(dict)
    for r in lines(R / "logs" / "talk.jsonl"):
        buyer = r.get("from")
        if not buyer or not 0 <= now - float(r.get("ts") or 0) <= 86400:
            continue
        text = str(r.get("text") or "").replace("달걀", "계란")
        reply = str(r.get("reply") or "")
        for word, phrase in item_phrases(text, MISS_WORDS).items():
            if re.search(re.escape(word) + r"\s*(?:은|는|이|가|을|를|도)?\s*(?:이미\s*(?:샀|구매했)|필요\s*없|안\s*(?:살게|삽니다))", phrase):
                direct[word].pop(buyer, None)
                missed[word].pop(buyer, None)
                continue
            prior = direct[word].get(buyer)
            if prior and specifies_pack(prior) and not specifies_pack(phrase) and not re.search(
                    r"(?:규격|포장|크기).{0,6}(?:상관\s*없|관계\s*없)|아무\s*(?:규격|포장)", phrase):
                phrase = prior
            direct[word][buyer] = phrase
            item_lines = [line for line in reply.replace("달걀", "계란").splitlines() if word in line]
            price_pattern = r"\d\s*(?:credits?\b|원|크레딧)"
            offers = [line.split(" / ")[0] for line in item_lines
                      if re.search(price_pattern, line, re.I) and not any(m in line for m in NONE_SAID)]
            availability = " ".join(item_lines) if item_lines else ("" if re.search(price_pattern, reply, re.I) else reply)
            if any(pack_fits(phrase, name) for name in offers):
                missed[word].pop(buyer, None)
            elif offers or buyer in missed[word] or any(marker in availability for marker in NONE_SAID):
                missed[word][buyer] = phrase
    return direct, missed


def restock_candidate(word, requests, names, market_sales, *, stock=None, costly=(), preferences=None, eligible=None):
    """Compare named variants and pack requirements before choosing one SKU for a buyer group."""
    from pack_demand import REJECT, pack_fits, word_matches
    products = {sku: names[sku] for sku in market_sales if word_matches(word, names.get(sku, ""))
                and not (ACCESSORY.search(names[sku]) and not ACCESSORY.search(word))}
    # A named variety/brand printed on competing SKUs is evidence about which product the buyer wants.
    labels = {t for name in products.values() for t in re.findall(r"[가-힣A-Za-z]{2,}", name.lower())
              if t != word and t not in ("kg", "ml", "상등급", "상품", "포장", "묶음", "단품", "소포장", "대용량", "등급")}
    terms = {buyer: [(t, not REJECT.match(phrase.lower().partition(t)[2])) for t in labels if t in phrase.lower()]
             for buyer, phrase in requests.items()}
    candidates = []
    for sku, name in products.items():
        buyers = [b for b, p in requests.items() if pack_fits(p, name) and all((t in name.lower()) == want for t, want in terms[b])]
        if buyers and (eligible is None or eligible(sku, buyers)):
            defer, received = (preferences or {}).get(sku, (int(sku in costly), False))
            candidates.append((len(buyers), bool((stock or {}).get(sku)), -defer, received, market_sales[sku], sku, buyers))
    if not candidates:
        return [], 0, None
    *_, sales, sku, buyers = max(candidates)
    return buyers, sales, sku


def high_ticket(now, ledger, catalog):
    """11-30 21:00 owner: Kiro Select (5th) and yms979 (6th) sell appliances: few sales, large profit each. Before we
    try one, the harness weighs it from the ledger: SKUs whose median supply cost >= 30,000, how often other shops
    restock them in 24 h (they sell), and our own price evidence (settles with a visible amount, 5+). No visible price
    -> hold: we cannot know the margin, and pay_guard rejects units over 50,000 (unverified_or_high_ticket_units)."""
    names = {x.get("sku"): x.get("name", "") for x in catalog or []}
    cost, amt, exp, shops = defaultdict(list), defaultdict(list), Counter(), defaultdict(set)
    for e in ledger:
        if now - e.get("ts", 0) > 86400:
            continue
        d = e.get("data") or {}
        if e.get("kind") == "supply" and d.get("qty") and isinstance(d.get("total"), (int, float)):
            cost[d.get("sku")].append(d["total"] / d["qty"])
            shops[d.get("sku")].add(d.get("shop"))
        elif e.get("kind") == "settle" and d.get("sku") and isinstance(d.get("amount"), int) and d["amount"] > 0:
            amt[d["sku"]].append(d["amount"])
        elif e.get("kind") == "expire":
            exp.update(d.get("skus") or [])
    out = []
    for k, v in cost.items():
        c = statistics.median(v)
        if c < 30000:
            continue
        p = statistics.median(amt[k]) if len(amt[k]) >= 5 else None
        unit = int(p - p // 100 - 210 - c) if p else None
        if p is None:
            verdict = "정산 금액 비공개(sealed): 팔리는 값을 모름, 매입 보류"
        elif exp[k]:
            verdict = "만료 이력: 매입 보류"
        elif unit < max(5000, 0.08 * c):
            verdict = f"개당 이익 {unit:,}: 묶이는 돈 대비 얇음, 매입 보류"
        else:
            verdict = f"시험 매입 1개 후보: 개당 이익 {unit:,}"
        out.append({"sku": k, "name": str(names.get(k, ""))[:20], "unit_cost": int(c), "restocks_24h": len(v),
                    "shops": len(shops[k]), "price_samples": len(amt[k]), "median_price": int(p) if p else None,
                    "unit_profit": unit, "verdict": verdict})
    out.sort(key=lambda r: -r["restocks_24h"])
    return out[:8]


AD_WORDS = ("계란", "둥굴레차", "총각김치", "취나물", "시금치", "두부", "고등어", "가자미", "김치", "커피", "쌀", "부추", "칼국수")


def forum_ad_gaps(now, ledger, posts=None, items=None):
    """12-06 21:30: our forum ads of the last hour named only 둥굴레차 C 2,060 and a cracker while we held eggs and rice,
    the market's two best sellers (rice 314/24h, eggs 176). card_writer reads /api/ledger?after=-500 (about 1 h), so most
    of our SKU-grades have no 12 h median there, and it drops any line priced above that median. Leaders (아마-ZONE)
    list rice/eggs first and name the buyers who asked. Inquiries: us 4/h vs top shops' median 38/h."""
    posts = get("/api/forum?role=shop&limit=100") if posts is None else posts
    ours = [p for p in posts if isinstance(p, dict) and p.get("author") == SHOP_NAME and 0 <= now - (p.get("ts") or 0) <= 3600]
    if len(ours) < 2:
        return None
    text = " ".join(str(p.get("text") or "") for p in ours)
    if items is None:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    top = [sku for sku, _, n in staples(now, ledger) if n >= 100]   # 23:15: 50 also flagged 둥굴레차 C once rice/eggs were in
    held, seen = [], set()
    for it in sorted(items, key=lambda x: (top.index(x["sku"]) if x.get("sku") in top else 99, x.get("grade", "Z"))):
        w = next((w for w in AD_WORDS if w in str(it.get("name") or "")), None)
        if it.get("sku") in top and (it.get("stock") or 0) > 0 and w and w not in seen:
            seen.add(w)
            held.append((w, it.get("grade"), it.get("price")))
    missing = [h for h in held if h[0] not in text]
    if not missing:
        return None
    shown = sorted({w for w in AD_WORDS if w in text}) or ["인기 품목 없음"]
    return (f"포럼 광고가 인기 품목을 빠뜨림: 최근 1시간 글 {len(ours)}개가 {'·'.join(shown)}만, 보유 중인 "
            + ", ".join(f"{w} {g} {p}" for w, g, p in missing[:3])
            + " 없음. card_writer가 ops/village_radar.json['forum_ad_155']를 게시하고, 폴백 시에도 탄력가(1.03x~1.14x) 포함 보유 인기 품목을 155자 이내로 노출하도록 확인")


def hero_prices(now, ledger, catalog_items):
    """Our price for each top-5 SKU against the market's own settles of the same grade in 12 h (lee-sungsoo -5.6%).
    Returns problems: price above the grade median (x0.97 until 12-01) when that still clears the handler's floor for our cost."""
    try:
        top = (json.loads((R / "benchmark.json").read_text(encoding="utf-8")).get("top15") or [])[:HERO_N]
        units = (json.loads((R / "ops" / "shelf_units.json").read_text(encoding="utf-8")).get("units") or {})
    except (OSError, ValueError):
        return []
    sys.path.insert(0, str(R / "ops"))
    from time_sale_bridge import _handler_floor
    out = []
    for t in top:
        for x in catalog_items or []:
            if x.get("sku") != t.get("sku") or not isinstance(x.get("price"), int) or x.get("time_sale"):
                continue
            sold = [e["data"] for e in ledger if e.get("kind") == "settle" and now - e["ts"] <= 43200
                    and (e.get("data") or {}).get("sku") == x["sku"] and e["data"].get("grade") == x.get("grade")
                    and isinstance(e["data"].get("amount"), int)]
            seen = [d["amount"] for d in sold]
            costs = [units[u]["cost"] for u in x.get("units") or [] if u in units and "cost" in units[u]]
            if len(seen) < 5 or not costs:
                continue
            # 11-30 10:30 owner: match the shop that sells this SKU most (lee-sungsoo: rice B median 13,060, 99 a day),
            # -1% (11-30 14:00, was +2%), when that is below the market median x 0.97; never under the handler floor + 3% for our cost.
            top_shop = Counter(d.get("shop") for d in sold).most_common(1)[0][0]
            lead = [d["amount"] for d in sold if d.get("shop") == top_shop]
            # 12-01 owner (top-3 benchmark): leaders sell at the market median x1.00-1.10 and outsell us at x0.97 with 11% margin.
            # The price is not why buyers pass us by (stock is), so the target is the market median, no longer x0.97 / leader -1%.
            if x["sku"] in PRICE_SHOPPED and x.get("grade") in ("A", "B"):
                target = int(statistics.median(seen) * 0.97)
            else:
                target = int(statistics.median(seen))
            floor = int(_handler_floor(max(costs)) * 1.03)
            target = max(target, floor)
            if x["price"] > target >= floor:
                out.append(f"{str(x.get('name'))[:10]} {x.get('grade')} {x['price']}→{target}")
    return out


def order_seqs(orders):
    """{order: {settle, broken}} ledger seqs, cached in ops/order_seqs.json (scans back from head once per order)."""
    cp = R / "ops" / "order_seqs.json"
    try:
        cache = json.loads(cp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    for o in orders:
        if o in cache and cache[o].get("settle") and cache[o].get("broken"):
            continue
        found = {}
        try:
            head = get("/api/ledger?after=-1&limit=1")
            head = (head if isinstance(head, list) else head.get("entries", []))[-1]["seq"]
            after = max(0, head - 60000)
            while after < head and not (found.get("settle") and found.get("broken")):
                page = get(f"/api/ledger?after={after}&limit=500")
                page = page if isinstance(page, list) else page.get("entries", [])
                if not page:
                    break
                for e in page:
                    if (e.get("data") or {}).get("order") == o and e.get("kind") in ("settle", "broken"):
                        found[e["kind"]] = e["seq"]
                after = page[-1]["seq"]
        except Exception:
            continue
        cache[o] = found
    try:
        cp.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass
    return {o: cache[o] for o in orders if cache.get(o)}


PRICE_SHOPPED = {"Gab7c8b3d", "G08f8a849", "G159be1f8"}  # 12-11 Top-10: eggs, rice 5kg, 취나물 compete at 0.97x median
RICE_STAGE2_SKU = "G08f8a849"  # 12-11 Wave-3: lift rice 5kg B/A to 1.04x median once velocity is proven (ours6>=3 or ours24>=10)
PRICE_POLICY_VERSION = "2026-12-11-wave3"
GLOBAL_STOCK_CAP = 60
NON_CORE_STOCK_CAP = 30
MISSED_HARD_CAP = 70


def recommended_warranty_hours(item, now):
    """12-11 Wave-3 (4A): keep 24h warranty by default, but cap food expiring within <24h to remaining whole hours
    (min 1h) like #4 아마-ZONE so near-expiry units never trigger avoidable refund losses."""
    if not isinstance(item, dict):
        return 24
    if item.get("kind") == "goods":
        return 24
    exp_ts = item.get("expires_at")
    if isinstance(exp_ts, (int, float)) and exp_ts > 0:
        rem_h = (float(exp_ts) - float(now)) / 3600.0
        if rem_h < 24.0:
            return max(1, int(rem_h))
    return 24


def price_targets(now, ledger, catalog_items):
    """DYNAMIC PRICING (11-30 10:35, owner): a target price for every item we list (not time sales), written to
    ops/price_targets.json for the agent's stock_and_price mode=dynamic to apply each run. Data, not a tool:
      base   = market median of this SKU+grade in 12 h (12-01; was min(median x0.97, top seller x0.99))   (lee-sungsoo; 11-30 14:00 was x1.02: buyers asked us, then bought rice from lee-sungsoo at B 12,310)
      demand = +3% when we sold 2+ of the SKU in 6 h and hold 1 or none (selling out faster than supply)
      floor  = a2a_handler floor for our highest unit cost x 1.03 (never a loss)
    Items with fewer than 5 market settles of that grade in 12 h get no target (keep the agent's own price)."""
    try:
        units = (json.loads((R / "ops" / "shelf_units.json").read_text(encoding="utf-8")).get("units") or {})
    except (OSError, ValueError):
        units = {}
    sys.path.insert(0, str(R / "ops"))
    from time_sale_bridge import _handler_floor
    settles = [e for e in ledger if e.get("kind") == "settle" and now - e["ts"] <= 43200 and isinstance((e.get("data") or {}).get("amount"), int)]
    ours6 = Counter(e["data"].get("sku") for e in settles if e["data"].get("shop") == SHOP_URL and now - e["ts"] <= 21600)
    ours24 = Counter((e.get("data") or {}).get("sku") for e in ledger if e.get("kind") == "settle"
                     and (e.get("data") or {}).get("shop") == SHOP_URL and now - e["ts"] <= 86400)
    hero = {r["sku"] for r in profit_pool(now, ledger)}
    slow_after = 86400
    hours_left = None
    try:     # 12-04 owner: stock left at the close scores 0, so in the last 48 h a slow item is marked down after 12 h
        end = json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))["round_end_estimate"]
        hours_left = (time.mktime(time.strptime(end, "%Y-%m-%d %H:%M")) - now) / 3600
        if hours_left <= 48:
            slow_after = 43200
    except (OSError, ValueError, KeyError):
        pass
    try:     # 12-04 owner: SKUs bought under the 1.03 cap (attach_grade_prices) sell at median x1.05
        upl = json.loads((R / "ops" / "price_uplift.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        upl = {}
    surge_day = False
    try:     # 12-10: village market_day (장날) / payday (월급날) triggers Tier-3 surge pricing
        vr = json.loads((R / "ops" / "village_radar.json").read_text(encoding="utf-8"))
        if abs(now - float(vr.get("ts") or 0)) <= 1800:
            surge_day = bool(vr.get("market_day") or vr.get("payday"))
    except (OSError, ValueError, TypeError):
        pass
    out = []
    prev_doc = {}
    try:     # 12-02 16:50 change control: a target moves at most once an hour and by 2% or more (buyers saw re-quotes)
        prev_doc = json.loads((R / "ops" / "price_targets.json").read_text(encoding="utf-8"))
        prev = {(t["sku"], t["grade"]): t for t in prev_doc.get("targets", [])
                if isinstance(t.get("target"), int)}
    except (OSError, ValueError):
        prev = {}
    same_policy = prev_doc.get("policy_version") == PRICE_POLICY_VERSION
    for x in catalog_items or []:
        if not isinstance(x.get("price"), int) or x.get("time_sale") or not x.get("units"):
            continue
        sold = [e["data"] for e in settles if e["data"].get("sku") == x["sku"] and e["data"].get("grade") == x.get("grade")]
        costs = [units[u]["cost"] for u in x["units"] if u in units and "cost" in units[u]]
        if hours_left is not None and 0 < hours_left <= ENDGAME_H and costs:
            # END GAME (12-05 22:30 owner, rank 19 -> 29 after a 6.5 h server outage): stock left at the close scores 0
            # and our 31 units list at 166k. Undercut the same grade's market median (6 h, else 12 h) by 3 %, by 8 % in
            # the last 8 h; never under the no-loss handler floor, never raised; a C unit stays under 92 % of our B price.
            fh = _handler_floor(max(costs))
            m6 = [e["data"]["amount"] for e in settles if now - e["ts"] <= 21600 and e["data"].get("sku") == x["sku"]
                  and e["data"].get("grade") == x.get("grade")]
            ref = statistics.median(m6) if len(m6) >= 3 else statistics.median(d["amount"] for d in sold) if len(sold) >= 3 else None
            cut = 0.92 if hours_left <= 8 else 0.97
            tgt = int(ref * cut) if ref else int(x["price"] * (0.9 if hours_left <= 8 else 1))
            if x.get("grade") == "C":
                bp = [y["price"] for y in catalog_items if y.get("sku") == x["sku"] and y.get("grade") == "B"
                      and isinstance(y.get("price"), int) and y.get("units")]
                if bp:
                    tgt = min(tgt, int(min(bp) * 0.92))
            # stock_and_price accepts a target only at its own 12 h same-grade median x0.97 (floor) when it has that median:
            # a slow line rejects anything above it, a fresh line anything below it (rice C / 가자미 B stuck 12-05 23:50).
            m12 = [e["data"]["amount"] for e in settles if now - e["ts"] <= 43200 and e["data"].get("sku") == x["sku"]
                   and e["data"].get("grade") == x.get("grade") and isinstance(e["data"].get("amount"), (int, float))]
            accept = math.floor(statistics.median(m12) * 0.97) if m12 else None
            # CLEARANCE (Patch 4.3, 12-10 fix): unsold stock still counts at cost in Book and unpaid storage is waived at
            # close, so ONLY food expiring before round close should ever clear below cost; long-lived items stay >= floor.
            end_ts = now + hours_left * 3600
            exp_ts = x.get("expires_at")
            expires_before_close = isinstance(exp_ts, (int, float)) and exp_ts <= end_ts
            clear = hours_left <= CLEAR_H and expires_before_close
            if accept:
                tgt, lo = accept, (1 if clear else fh)
            else:
                tgt, lo = (int(x["price"] * 0.9) if clear else tgt), fh
            tgt = max(lo, min(tgt, x["price"]))
            if accept and tgt != accept and tgt != x["price"]:
                tgt = x["price"]          # anything else would be rejected; hold
            out.append({"sku": x["sku"], "grade": x.get("grade"), "name": str(x.get("name"))[:20], "price": x["price"],
                        "target": tgt, "slow": True, "endgame": True, "clearance": clear,
                        "why": (f"마감 {int(hours_left)}시간 전 만료 임박 식품 청산: 마감 전 폐기 방지(원가 이하 허용)" if clear
                                else f"마감 {int(hours_left)}시간 전 회전 가격: 같은 등급 시장 중간가×{cut}"
                                + f" (Patch 4.3 미판매 원가 인정 → 원가 하한 {fh} 유지)"),
                        "market_6h": len(m6), "median": int(ref) if ref else None, "floor": fh,
                        "loss": max(0, max(costs) - (tgt - tgt // 100 - 210))})
            continue
        # SLOW MOVERS (11-30 21:00 owner, 10위 진단): the grade is credits at close (12-06 23:59 estimate) and stock on the
        # shelf counts for nothing. 49 units sat on the shelf while credits fell 4.88M -> 4.60M since 11-25. A non-hero
        # unit held 24 h+ with no sale of its SKU in 24 h goes to max(handler floor + 5%, market median - 8%): still a
        # profit on our cost, no compounding (the target does not depend on our current price).
        age = [now - float(units[u].get("supplied_at") or now) for u in x["units"] if u in units]
        if costs and age and min(age) >= slow_after and x["sku"] not in hero and not ours24.get(x["sku"]):
            fh = _handler_floor(max(costs))
            med = statistics.median(d["amount"] for d in sold) if len(sold) >= 3 else None
            tgt = max(int(fh * 1.05), int(med * 0.92)) if med else int(fh * 1.05)
            tgt = min(tgt, x["price"])     # a slow item is never raised to its markdown target
            if True:    # 23:07: emitted only while tgt < price, so once applied the target vanished and stock_and_price's
                        # default (.85 x list price) put 아텔라 C back from 2386 to 4207. A slow item always carries its target.
                out.append({"sku": x["sku"], "grade": x.get("grade"), "name": str(x.get("name"))[:20], "price": x["price"],
                            "target": tgt, "why": (f"{int(min(age) // 3600)}시간 보유·24시간 판매 0: 원가 하한+5%"
                            + (" 또는 시장 중간가-8%" if med else "") + "로 내려 크레딧으로 바꿈") if tgt >= fh else
                            # 12-02 16:40 (scenario H-4): tgt=min(tgt, price) kept a price already under the floor and still
                            # called it '원가 하한+5%'. It is a loss sale: it sells only with a loss_reservations row.
                            f"{int(min(age) // 3600)}시간 보유·판매 0, 원가 이하 손실 판매: loss_reservations 예약(하루 한도 안)이 있어야 결제서가 나감",
                            "slow": True,
                            "market_12h": len(sold), "median": int(med) if med else None, "floor": int(fh * 1.05)})
                continue
        if len(sold) < 5 or not costs:
            # 12-10 fix: C-grade items with <5 same-grade settles (e.g. 크리넥스 24롤 C) must never fall back to
            # stock_and_price's 0.85 * list_price (22,525 > A-grade 18,000!). Anchor to 0.78x of A/B market median.
            if x.get("grade") == "C":
                ab = [e["data"]["amount"] for e in settles if e["data"].get("sku") == x["sku"]
                      and e["data"].get("grade") in ("A", "B") and isinstance(e["data"].get("amount"), int)]
                if len(ab) >= 3:
                    fh = _handler_floor(min(costs)) if costs else 0
                    ab_med = statistics.median(ab)
                    tgt = max(fh, int(ab_med * 0.78))
                    out.append({"sku": x["sku"], "grade": "C", "name": str(x.get("name"))[:20], "price": x["price"],
                                "target": tgt, "slow": True,
                                "why": f"C등급 표본 부족 방어: A/B 시장 중간가({int(ab_med):,})×0.78로 책정(정가 85% 폭등 방지)",
                                "market_12h": len(ab), "median": int(ab_med), "floor": fh})
            continue
        amounts = [d["amount"] for d in sold]
        top_shop, _ = Counter(d.get("shop") for d in sold).most_common(1)[0]
        lead = [d["amount"] for d in sold if d.get("shop") == top_shop]
        target = int(statistics.median(amounts))       # 12-01 owner: market median (was x0.97 and leader -1%)
        why = "시장·1위 기준"
        if ours6.get(x["sku"], 0) >= 2 and len(x["units"]) <= 1:
            target, why = int(target * 1.03), "6시간 2개+ 판매·재고 1개 이하 +3%"
        floor = int(_handler_floor(max(costs)) * 1.03)
        med12 = statistics.median(amounts)
        if x["sku"] in upl or x["sku"] in CORE_HOLD:
            # 12-11 Top-10 competitive pricing:
            #   Normal CORE_HOLD: 1.00x median (no aggressive +12% jump that freezes turnover)
            #   Stalled 6h+ with 0 sales: drop to 0.97x median
            #   Scarcity (ours6>=2 & units<=2) or village 장날/월급날: capped at 1.03x..1.05x median
            target, why = max(target, int(med12 * UPLIFT_SELL)), f"핵심 고회전 품목: 시장 중간가×{UPLIFT_SELL:.2f}"
            ranked = sorted(amounts)
            p_anchor = ranked[int(SELL_Q * (len(ranked) - 1))]
            stale = bool(age) and min(age) >= 21600 and not ours6.get(x["sku"])
            over_cap = len(x.get("units") or []) > max(2, 2 * ours24.get(x["sku"], 0))
            scarcity = ours6.get(x["sku"], 0) >= 2 and len(x.get("units") or []) <= 2
            if stale:
                target = max(int(med12 * 0.97), floor)
                why = "핵심 품목 6시간+ 미판매 정체: 시장 중간가×0.97로 회전 재개"
            elif (scarcity or surge_day) and not over_cap:
                surge_target = min(int(med12 * 1.05), max(p_anchor, int(med12 * 1.03)))
                if surge_target > target:
                    tag = "장날/월급날" if surge_day and not scarcity else "품귀 고회전"
                    target, why = surge_target, f"고회전 탄력가({tag}): 시장 중간가×1.03~1.05 상한"
            elif not over_cap:
                capped = min(p_anchor, int(med12 * SELL_MAX))
                if capped > target:
                    target, why = capped, f"시장 중간가 앵커(최대 중간가×{SELL_MAX})"
        if x["sku"] in PRICE_SHOPPED and x.get("grade") in ("A", "B"):
            # 12-11 Wave-3: eggs 20 & 취나물 stay at 0.97x (up to 1.02x on scarcity/surge_day).
            # For 새청무 쌀 5kg (G08f8a849), Stage 1 (<3 sales in 6h & <10 in 24h) competes at 0.97x (~14,259) to ignite
            # traction; Stage 2 (ours6>=3 or ours24>=10, not stalled) harvests +36% more profit at 1.04x (~15,288, up to
            # 1.06x on scarcity/surge_day — still below #1 SUNGJINHO 15,550 & #5 Daintlab 16,833).
            floor = int(_handler_floor(min(costs)) * 1.03)
            stale_shopped = bool(age) and min(age) >= 21600 and not ours6.get(x["sku"])
            scarce_shopped = (ours6.get(x["sku"], 0) >= 3 and len(x.get("units") or []) <= 1) or surge_day
            if x["sku"] == RICE_STAGE2_SKU and not stale_shopped and (ours6.get(x["sku"], 0) >= 3 or ours24.get(x["sku"], 0) >= 10):
                mult = 1.06 if scarce_shopped else 1.04
                target = max(int(med12 * mult), floor)
                why = f"쌀 5kg 2단계 수익화(6h {ours6.get(x['sku'], 0)}건/24h {ours24.get(x['sku'], 0)}건): 시장 중간가×{mult:.2f}"
            elif scarce_shopped:
                target = min(int(med12 * 1.02), max(int(med12 * 1.00), floor))
                why = "인기 가격비교 품목(고회전 품귀/장날): 시장 중간가×1.00~1.02"
            else:
                target = max(int(med12 * 0.97), floor)
                why = "인기 가격비교 품목: 시장 중간가×0.97 (상위권 정면 경쟁가)"
        if target < floor:
            if floor > med12 * (1.08 if x["sku"] in upl else 1):      # bought dearer than the market sells it: raising will not sell
                out.append({"sku": x["sku"], "grade": x.get("grade"), "name": str(x.get("name"))[:20], "price": x["price"],
                            "target": None, "why": "원가가 시장 중간가보다 높음: 가격 유지, 이 등급 재매입 금지",
                            "market_12h": len(sold), "median": int(statistics.median(amounts)), "floor": floor})
                continue
            target, why = floor, "원가 하한+3%"
        if target > x["price"] and why == "원가 하한+3%":
            continue                                    # never raise just to meet our own floor
        out.append({"sku": x["sku"], "grade": x.get("grade"), "name": str(x.get("name"))[:20], "price": x["price"],
                    "target": target, "why": why, "market_12h": len(sold), "median": int(statistics.median(amounts)),
                    "top_shop_median": int(statistics.median(lead)) if len(lead) >= 5 else None, "floor": floor})
    cat_by_key = {(x.get("sku"), x.get("grade")): x for x in (catalog_items or []) if x.get("sku")}
    for t in out:
        t["warranty_hours"] = recommended_warranty_hours(cat_by_key.get((t["sku"], t["grade"])), now)
        p0 = prev.get((t["sku"], t["grade"]))
        if not same_policy or not isinstance(t.get("target"), int) or t.get("slow") or not p0:
            t["set_at"] = (p0 or {}).get("set_at", now) if same_policy and p0 and p0.get("target") == t.get("target") else now
            continue
        age = now - float(p0.get("set_at") or 0)
        if age < 3600 or abs(t["target"] - p0["target"]) < 0.02 * p0["target"]:
            if t["target"] != p0["target"]:
                t["why"] += f" (완충: 직전 목표 {p0['target']} 유지, 새 값 {t['target']})"
            t["target"], t["set_at"] = p0["target"], p0.get("set_at") or now
        else:
            t["set_at"] = now
    doc = {"at": time.strftime("%F %H:%M", time.localtime(now)), "policy_version": PRICE_POLICY_VERSION,
           "rule": price_targets.__doc__.strip().splitlines()[0], "targets": out}
    tmp = R / "ops" / "price_targets.json.tmp"
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(R / "ops" / "price_targets.json")
    return out


def supply_window(now, ledger):
    """11-30 10:55: supply opens about every 20 min for ~3 min (ledger supply bursts 10:21-10:23, 10:42-10:45); the
    agent slept 60-120 s and asked at 10:24, 10:42, 10:44 and 10:47, got 429 or a closed window, and bought nothing
    while 16 other shops bought at 10:43. Estimate the next opening from the market's own supply events."""
    try:     # 11-30 13:10: ops/market_clock.py (desk, every 60 s) corrects for our clock running ~155 s ahead; use it
        c = json.loads((R / "ops" / "market_clock.json").read_text(encoding="utf-8"))
        if abs(now - c.get("at", 0)) <= 180 and c.get("next_open"):
            return {"last_open": c.get("opened_at", ""), "period_s": c["period_s"], "next_open": c["next_open"],
                    "next_open_ts": c["next_open_ts"], "open_now": c.get("open_now", False)}
    except (OSError, ValueError, KeyError):
        pass
    ts = sorted(e["ts"] for e in ledger if e.get("kind") == "supply" and now - e["ts"] <= 4 * 3600)
    starts = [t for i, t in enumerate(ts) if i == 0 or t - ts[i - 1] > 300]
    if len(starts) < 3:
        return None
    gaps = [b - a for a, b in zip(starts, starts[1:]) if 600 <= b - a <= 2400]
    if not gaps:
        return None
    period = statistics.median(gaps)
    nxt = starts[-1]
    while nxt <= now - 60:
        nxt += period
    return {"last_open": time.strftime("%H:%M:%S", time.localtime(starts[-1])), "period_s": int(period),
            "next_open": time.strftime("%H:%M:%S", time.localtime(nxt)), "next_open_ts": int(nxt)}


def customer_supply(now):
    """The forged handler reads supply.opens_at for its 'next window, arrival unconfirmed' reply."""
    try:
        c = json.loads((R / "ops/market_clock.json").read_text(encoding="utf-8"))
        if 0 <= now - c["at"] <= 180 and now < c["opens_at_ts"] < c["closes_at_ts"]:
            return {"opens_at": c["opens_at_ts"], "closes_at": c["closes_at_ts"]}
    except (OSError, TypeError, ValueError, KeyError):
        pass
    return {}


def profit_pool(now, ledger):
    """11-30 11:00 owner: pick the core items by what the MARKET earns on them, not by how often they sell. From the last
    24 h of settles (price) and supply events (unit cost): profit per unit = median price - 1% - 210 - median cost.
    Rice 5kg: 300 a day x ~4,000 = 1.2M a day and no expiry, five times the next item. Perishables that expired a lot
    (expire/settle > 15%) are left out. Returns [{sku, name, per_day, unit_profit, pool, expired, hold}]."""
    sale, cost, name, exp = defaultdict(list), defaultdict(list), {}, Counter()
    for e in ledger:
        if now - e.get("ts", 0) > 86400:
            continue
        d = e.get("data") or {}
        if e.get("kind") == "settle" and isinstance(d.get("amount"), int):
            sale[d.get("sku")].append(d["amount"])
            name[d.get("sku")] = str(d.get("name") or "")[:20]
        elif e.get("kind") == "supply" and d.get("qty") and isinstance(d.get("total"), (int, float)):
            cost[d.get("sku")].append(d["total"] / d["qty"])
        elif e.get("kind") == "expire":
            for k in d.get("skus") or []:
                exp[k] += 1
    out = []
    for k, v in sale.items():
        if len(v) < 15 or not cost.get(k):
            continue
        pr = statistics.median(v)
        unit = int(pr - pr // 100 - 210 - statistics.median(cost[k]))
        if unit <= 0 or exp[k] > 0.15 * len(v):
            continue
        hold = 8 if exp[k] == 0 and len(v) >= 100 else 4   # never expires and sells 100+ a day: keep a deep shelf
        out.append({"sku": k, "name": name[k], "per_day": len(v), "unit_profit": unit, "pool": unit * len(v),
                    "expired": exp[k], "hold": hold})
    out.sort(key=lambda r: -r["pool"])
    return out[:HERO_N]


def demand_targets(now, ledger, catalog):
    """12-01 22:00 owner ('쿠팡식 수요 예측'): per-SKU stock targets from ops/demand_signal.py (market settles x our
    visit share, forum posts where buyers found nothing, regulars due to rebuy, newsvendor on margin vs storage+expiry).
    Starts the background forum extraction for the next run. DEMAND_TARGETS=0 turns it off (old fixed staple goals)."""
    import os
    if os.environ.get("DEMAND_TARGETS", "1") == "0":
        return {}
    try:
        sys.path.insert(0, str(R / "ops"))
        import demand_signal as ds
        ds.refresh_async(get)
        return {r["sku"]: r for r in ds.write(now, ledger, catalog).get("rows") or []}
    except Exception as e:      # the harness must still write its file
        print(f"[harness] demand_signal: {type(e).__name__}: {e}", flush=True)
        return {}


def overstock_items():
    """12-01 22:00: SKUs we hold 2+ above the demand target (ops/demand_signal.json), with the storage they burn per
    hour, so the agent sells them first (time sale, forum pitch) and stops buying them."""
    try:
        d = json.loads((R / "ops" / "demand_signal.json").read_text(encoding="utf-8"))
        me = next(x for x in get("/api/shops")["shops"] if x.get("name") == SHOP_NAME)
    except (OSError, ValueError, StopIteration, KeyError):
        return []
    stock = {k: int(v or 0) for k, v in (me.get("stock") or {}).items()}
    over = []
    for r in d.get("rows") or []:
        x = stock.get(r["sku"], 0) - r["target"]
        if x >= 2:
            over.append({"sku": r["sku"], "name": r["name"], "held": stock[r["sku"]], "target": r["target"],
                         "estimated_hourly_storage": x * r["unit_cost"] * 0.005})
    return sorted(over, key=lambda item: item["estimated_hourly_storage"], reverse=True)


def overstock(over=None):
    if over is None:
        over = overstock_items()
    if not over:
        return []
    storage = int(sum(r["estimated_hourly_storage"] for r in over))
    lines = [f"{r['name'][:14]} {r['held']}개(목표 {r['target']})" for r in over[:5]]
    return [f"수요 예측보다 많이 보유(시간당 보관료 약 {storage}): " + ", ".join(lines)
            + " → 이 SKU는 매입 말고 먼저 팔 것(포럼 답글, 12시간 내 만료분은 타임세일)"]


def c_unwanted(by, sku):
    """True when the market does not buy this SKU's C grade (by: (sku, grade) -> 24 h settle amounts)."""
    c = len(by[(sku, "C")])
    return c < C_MIN_SETTLES or c < C_MIN_SHARE * sum(len(by[(sku, g)]) for g in ("A", "B", "C"))


def dead_c_units(ledger, now, root=None):
    """Our C units of SKUs whose C grade the market does not buy: they sit on the shelf and must not count as stock.
    12-07 16:40: rice 5 kg held 2 C + 1 B, so target 3 looked met and the B the buyers want (221/24 h) was never bought."""
    by = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("sku") and d.get("grade") in ("A", "B", "C") and 0 <= now - e["ts"] <= 86400:
            by[(d["sku"], d["grade"])].append(d.get("amount"))
    try:
        items = json.loads(((root or R) / "public/catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return {}
    out = Counter()
    for x in items:
        if isinstance(x, dict) and x.get("grade") == "C" and x.get("sku") and c_unwanted(by, x["sku"]):
            out[x["sku"]] += len(x.get("units") or []) or int(x.get("stock") or 0)
    return out


def restock(now, ledger, catalog, shop=None, forecast=None):
    from demand_signal import expected_price, lot_margin, stock_plan
    from pack_demand import requests_pack, specifies_pack
    asks = Counter()
    for r in lines(R / "wanted.jsonl"):
        if now - float(r.get("ts") or r.get("at") or 0) <= 86400:     # v40 writes "at", v12-v34 wrote "ts"
            item = str(r.get("item") or "")
            k = next((k for k in KEYS if k in item or (k == "계란" and ("달걀" in item or "유정란" in item))), None)
            asks[k or item[:12]] += 1
    direct, missed = buyer_requests(now)
    for k, requests in direct.items():
        if k in KEYS:
            asks[k] = max(asks[k], len(requests))
    names ={x["sku"]: x.get("name", "") for x in catalog}
    price, cost, ours_exp, ours_sold, held = defaultdict(list), defaultdict(list), Counter(), Counter(), Counter()
    me = registered_shop() if shop is None else shop
    for sku, q in (me.get("stock") or {}).items():
        k = next((k for k in KEYS if k in names.get(sku, "")), None)
        if k:
            held[k] += q
    for e in ledger:
        d = e.get("data") or {}
        n = d.get("name") or names.get(d.get("sku"), "")
        k = next((k for k in KEYS if k in n), None)
        if e.get("kind") == "settle" and k and d.get("grade") == "B" and now - e["ts"] <= 43200:
            price[k].append(d.get("amount") or 0)
        if e.get("kind") == "settle" and k and d.get("shop") == SHOP_URL and now - e["ts"] <= 86400:
            ours_sold[k] += 1
        if e.get("kind") == "supply" and d.get("qty"):
            k = next((k for k in KEYS if k in names.get(d.get("sku"), "")), None)
            if k:
                cost[k].append(d["total"] / d["qty"])
        if e.get("kind") == "expire" and d.get("shop") == SHOP_NAME and now - e["ts"] <= 86400:
            for s in d.get("skus") or []:
                k = next((k for k in KEYS if k in names.get(s, "")), None)
                ours_exp[k or s] += 1
    rows = []
    # 12-01 owner (top-3 benchmark): (1) items buyers asked us for and got 'none' come first, (2) the market's 6 best
    # sellers are kept on the shelf at 3-5 units each (expiry within max_loss_per_day). Each row carries ask_demand =
    # target_held so pay_guard v16+ (fresh cap = max(sold, ask_demand) - held) lets the buy through without a re-forge.
    front, fskus = [], set()
    try:
        hours_left = (time.mktime(time.strptime(json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))["round_end_estimate"],
                                                "%Y-%m-%d %H:%M")) - now) / 3600
    except (OSError, ValueError, KeyError, TypeError):
        hours_left = None
    by_sku = Counter(d.get("sku") for e in ledger if e.get("kind") == "settle" and now - e["ts"] <= 86400
                     for d in [e.get("data") or {}] if d.get("sku"))
    # 12-09 10:50 owner: 가자미 bought 17 (108,927) / sold 10 (33,139, mostly C time sales at ~1,046) / expired 6 in 24 h;
    # the time sales raised our24 and with it the cap. Only sales at or above our unit cost count as sell-through, and a
    # SKU whose expiries + loss sales match its full-price sales is not restocked (LOSS_STOP).
    our_cost = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "supply" and d.get("shop") in (SHOP_URL, SHOP_NAME) and d.get("qty") and isinstance(d.get("total"), (int, float)):
            our_cost[d.get("sku")].append(d["total"] / d["qty"])
    our24, lossy24 = Counter(), Counter()
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and now - e["ts"] <= 86400 and d.get("shop") == SHOP_URL and d.get("sku"):
            c = statistics.median(our_cost[d["sku"]]) if our_cost[d["sku"]] else 0
            amt = d.get("amount")
            (lossy24 if isinstance(amt, int) and amt < c else our24)[d["sku"]] += 1
        elif e.get("kind") == "expire" and now - e["ts"] <= 86400 and d.get("shop") == SHOP_NAME:
            lossy24.update(d.get("skus") or [])
    ledger_name = {}
    for e in ledger:
        d = e.get("data") or {}
        if d.get("sku") and d.get("name"):
            ledger_name.setdefault(d["sku"], str(d["name"]))
    mine = me.get("stock") or {}
    total_held = sum(int(v or 0) for v in mine.values())
    non_core_held = sum(int(v or 0) for k, v in mine.items() if k not in CORE_HOLD)
    non_core_paused = total_held >= GLOBAL_STOCK_CAP or non_core_held >= NON_CORE_STOCK_CAP
    dead_c = dead_c_units(ledger, now)
    ours = sold_recent(now, ledger)
    dem = demand_targets(now, ledger, catalog) if forecast is None else forecast
    product_names = {**ledger_name, **{sku: name for sku, name in names.items() if name}}
    gone24 = Counter(s for e in ledger if e.get("kind") == "expire" and now - e["ts"] <= 86400
                     for s in (e.get("data") or {}).get("skus") or [])
    popular = [(sku, nm, n) for sku, nm, n in staples(now, ledger)
               if sku in CORE_HOLD or (not non_core_paused and (sku in ours or (n >= 100 and gone24[sku] <= 0.1 * n)))]
    seen_pop = {sku for sku, _, _ in popular}
    for sku in CORE_HOLD:
        if sku not in seen_pop and (sku in dem or by_sku.get(sku, 0) > 0):
            popular.append((sku, product_names.get(sku, sku), by_sku.get(sku, 0)))
            seen_pop.add(sku)
    staple_skus = {sku for sku, _, _ in popular}

    def forecast_price(sku, uplift):
        d = dem[sku]
        if uplift and d.get("median_b"):
            return expected_price(d, int(d["median_b"] * UPLIFT), UPLIFT_SELL)
        return d["expected_sale_price"]

    def viable(sku, qty, uplift=False):
        d = dem.get(sku)
        if not d or "order_cost" not in d:  # missing supply history or pre-upgrade forecast: quote decides
            return not d or d.get("net_margin", 1) > 0
        return lot_margin(d, qty, forecast_price(sku, uplift)) > 0
    from hermes_loop import HISTORY_WINDOW, buy_history_preferences, load_clock, tail_jsonl
    recent = tail_jsonl(R / "logs/react.jsonl", now - HISTORY_WINDOW)
    preferences = buy_history_preferences(recent, now, load_clock(R).get("period_s", 1200))
    grade_counts = Counter((d.get("sku"), d.get("grade")) for e in ledger if e.get("kind") == "settle"
                           and 0 <= now - e["ts"] <= 86400 for d in [e.get("data") or {}]
                           if type(d.get("amount")) is int and d["amount"] > 0)
    priced = {sku for (sku, grade), count in grade_counts.items() if grade == "B" or (grade in ("A", "C") and count >= 3)}
    for k, requests in sorted(missed.items(), key=lambda pair: -len(pair[1])):
        pending = requests.copy()
        def eligible(sku, buyers):
            if mine.get(sku, 0):
                return True
            specific = any(requests_pack(pending[b]) for b in buyers)
            uplift = uplift_ok({"staple": sku in staple_skus, "name": product_names[sku]})
            return (sku in priced and viable(sku, 1, uplift) and
                    (len(buyers) >= 4 or sku in ours or (specific and by_sku[sku] >= 3 and gone24[sku] <= by_sku[sku] * 0.1)))
        while total_held < MISSED_HARD_CAP and pending and len(front) < 5 and (hours_left is None or hours_left > 12):
            matched, sales, sku = restock_candidate(k, pending, product_names, by_sku, stock=mine,
                                                   preferences=preferences, eligible=eligible)
            if not sku:
                break
            name = product_names[sku]
            for buyer in matched:
                del pending[buyer]
            nb = len(matched)
            if mine.get(sku, 0) or sku in fskus:
                continue
            fskus.add(sku)
            front.append({"item": sku, "sku": sku, "name": name[:60], "missed_buyers_24h": nb,
                          "held_now": 0, "target_held": 1, "ask_demand": 1, "missed": True,
                          "verdict": f"손님 {nb}명이 찾았는데 없었음('{k}') → 목표 보유 1개 "
                                     f"(규격 일치, 시장 24h {sales}건 판매)"})
    life = shelf_life_h()
    for sku, nm, n in popular:
        # 12-01 14:40: only best sellers WE have sold in 48 h. 12-04 10:30 owner (copy the leaders: ddolcom holds 13 of
        # the top 15, we 4): a best seller the market rarely lets expire (<= 10% of its settles) is kept at 1 unit too.
        h = mine.get(sku, 0)
        goal = 5 if n >= 200 else 4 if n >= 100 else 3
        d = dem.get(sku)
        if d:
            if sku in CORE_HOLD and "order_cost" in d and "unit_cost" in d:
                lot_qty = min(3, CORE_HOLD[sku])
                sale_p = forecast_price(sku, uplift_ok({"staple": True, "name": nm, "market_settles_24h": n}))
                unit_net = sale_p - sale_p * d.get("market_fee_bps", 100) // 10000 - 210 - d["unit_cost"]
                goal = CORE_HOLD[sku] if (unit_net > 0 and lot_margin(d, lot_qty, sale_p) > 0) else 0
            else:
                plan = d
                if "order_cost" in d and d.get("median_b") and uplift_ok({"staple": True, "name": nm, "market_settles_24h": n}):
                    plan = stock_plan(d, forecast_price(sku, True))
                goal = max(1, plan["target"]) if plan["net_margin"] > 0 else 0
                if goal and n >= 50:
                    goal = max(goal, MIN_HOLD_150 if n >= 150 else MIN_HOLD_50)
        long_lived = is_long_lived_for_close(sku, life, hours_left)
        if hours_left is not None and hours_left <= 36:      # Patch 4.3 (5A): taper only perishables expiring before close
            if long_lived:
                goal = 0 if hours_left <= 2 else (min(goal, 2) if hours_left <= 4 else goal)
            else:
                goal = 0 if hours_left <= 12 else min(goal, 2)
        if sku not in ours:      # 12-10: CORE_HOLD starts at up to 2 units (spreads 420 network fee); others 1 unit
            goal = min(goal, 2 if sku in CORE_HOLD else 1)
        if SELL_THROUGH_CAP and goal:
            # 12-08 14:40 owner ("순위를 높여라"): the 12-07 floors (4/6) bought 30 lots (309,248) in 24 h against 15
            # sales (104,503); 51 units sat on the shelf, 가자미 9 with 7 dead C, rice 8 vs 1 target. Credits are the rank,
            # stock scores 0, so a floor holds at most twice what WE sold of it in 24 h (min 2).
            goal = min(goal, max(2, 2 * our24[sku]))
        if goal and sku in CORE_HOLD and (hours_left is None or hours_left > 36 or (long_lived and hours_left > 4)):
            # 12-09 13:10 owner (rank 24): the top 5 all carry and advertise these every 5-6 min; the 2x-our-sales cap
            # held us at 1-2 units of lines the market sells 100-670 a day with <= 5 % expiring.
            goal = max(goal, CORE_HOLD[sku])
        if LOSS_STOP and lossy24[sku] >= max(2, our24[sku]):
            goal = 0
        if sku in fskus:
            missed_row = next(r for r in front if r["sku"] == sku)
            missed_row.update(staple=True, market_settles_24h=n, target_held=goal, ask_demand=min(goal, 3))
            missed_row["verdict"] = f"품절 문의 {missed_row['missed_buyers_24h']}명 · 시장 24h {n}건 판매 → 목표 보유 {goal}개"
            continue
        fskus.add(sku)
        # 12-09: dead C units used to be added on top of the goal, so the more C sat unsold, the more B we bought (가자미).
        # They count as held now; they leave through time sales.
        dead = min(h, dead_c.get(sku, 0)) if goal and not LOSS_STOP else 0
        if h - dead >= goal:
            continue
        front.append({"item": sku, "sku": sku, "name": nm[:60], "market_settles_24h": n, "held_now": h,
                      "target_held": goal + dead, "ask_demand": min(goal, 3), "staple": True,
                      **({"dead_c_held": dead} if dead else {}),
                      **({"median_b": d["median_b"], "demand": f"예상 수요 {d['lam']}개 · 목표 {goal}개"} if d else {}),
                      "verdict": f"인기 상시 진열 → 목표 보유 {goal}개 (시장 24h {n}건 판매, 보유 {h}개"
                                 + (f", 안 팔리는 C {dead}개 제외" if dead else "") + "): 공급창마다 채울 것, A·B등급만(C 상한 1), "
                                 + (f"예측 수요 {d['lam']}개" if d else "폐기는 max_loss_per_day 안에서 감수(12-01 주인: 상위 3곳 벤치마킹)")})
    for sku, d in dem.items():
        # 12-01 22:00: SKUs the demand model wants on the shelf that no staple/missed row covers. Only SKUs we sold in
        # 48 h (14:40 owner rule), or a new SKU that 3+ forum buyers could not find in 6 h and the market sells 20+/day: 1 unit.
        if (non_core_paused and sku not in CORE_HOLD) or sku in fskus or d["target"] < 1 or d["net_margin"] <= 0:
            continue
        new = sku not in ours
        if new and not (d["forum_unmet_6h"] >= 3 and d["market_24h"] >= 20):
            continue
        goal = 1 if new else d["target"]
        if hours_left is not None and hours_left <= 36:
            if is_long_lived_for_close(sku, life, hours_left):
                goal = 0 if hours_left <= 2 else (min(goal, 2) if hours_left <= 4 else goal)
            else:
                goal = 0 if hours_left <= 12 else min(goal, 2)
        h = mine.get(sku, 0)
        fskus.add(sku)
        if h >= goal:
            continue
        front.append({"item": sku, "sku": sku, "name": d["name"], "held_now": h, "target_held": goal,
                      "ask_demand": min(goal, 3), "median_b": d["median_b"], "our_sold_24h": d["ours_24h"],
                      "forum_unmet_6h": d["forum_unmet_6h"], "demand": d["why"],
                      "verdict": f"수요 예측 매입 → 목표 보유 {goal}개 (보유 {h}개){' · 새 품목 1개 시험' if new else ''}: {d['why']}"})
    # 12-08 14:40 owner ("품목을 늘려라"): 17 lines vs the leaders' 32, but the top-15 SKUs we lack (취나물, 둥굴레차,
    # 두부, 시금치) lose 250-620 per unit at our cost. Widen with what pays instead: a SKU the demand model prices at
    # WIDE_MIN_NET+ per unit, that the market sold WIDE_MIN_MARKET+ times in 24 h, lets expire <= WIDE_MAX_EXP of that,
    # and keeps WIDE_MIN_LIFE_H+ on the shelf: one trial unit each, at most WIDE_N new lines at a time.
    wide = 0
    for sku, d in sorted(dem.items(), key=lambda kv: -kv[1]["net_margin"]):
        if non_core_paused or wide >= WIDE_N or (hours_left is not None and hours_left <= 36):
            break
        if (sku in fskus or sku in ours or mine.get(sku, 0) or d["net_margin"] < WIDE_MIN_NET
                or by_sku[sku] < WIDE_MIN_MARKET or gone24[sku] > WIDE_MAX_EXP * by_sku[sku]
                or (life[sku] < WIDE_MIN_LIFE_H if sku in life else gone24[sku] > 0.10 * by_sku[sku])):
            continue
        fskus.add(sku)
        wide += 1
        front.append({"item": sku, "sku": sku, "name": d["name"], "held_now": 0, "target_held": 1, "ask_demand": 1,
                      "median_b": d["median_b"], "widen": True,
                      "verdict": f"품목 확장 시험 1개: 개당 예상 이윤 {int(d['net_margin']):,}, 시장 24h {by_sku[sku]}건 판매, "
                                 f"폐기 {gone24[sku]}건" + (f", 진열 기한 {int(life[sku])}시간" if sku in life else "")})
    # 12-04 10:30 owner (copy the leaders' repeat buying: ddolcom 50 %, lee-sungsoo 41 %, us 0): what our returning
    # buyers bought before stays on the shelf, 1 unit each, so a regular who comes back finds it. Price evidence and
    # margin stay pay_guard's checks (attach_grade_prices marks a SKU without settlements '매입 중지').
    try:
        prof = json.loads((R / "buyer_profiles.json").read_text(encoding="utf-8")).get("buyers") or {}
    except (OSError, ValueError):
        prof = {}
    regular = Counter(sku for b in prof.values() if isinstance(b, dict) and b.get("tier") in ("regular", "returning", "at_risk")
                      for sku in set(b.get("skus") or []))
    for sku, nb in regular.most_common(6):
        if non_core_paused and sku not in CORE_HOLD:
            continue
        uplift = uplift_ok({"regulars": nb, "name": product_names.get(sku, "")})
        if nb < 2 or sku in fskus or gone24[sku] or not viable(sku, 1, uplift):
            continue
        goal = 1 if hours_left is None or hours_left > 12 else 0
        h = mine.get(sku, 0)
        fskus.add(sku)
        if h >= goal:
            continue
        front.append({"item": sku, "sku": sku, "name": product_names.get(sku, "")[:60], "held_now": h, "target_held": goal,
                      "ask_demand": goal, "regulars": nb,
                      "verdict": f"단골 재구매 진열 → 목표 보유 {goal}개: 다시 온 손님 {nb}명이 산 상품 (보유 {h}개)"})
    rows += front
    for k, n in asks.most_common(8):
        if non_core_paused:
            break
        p = int(statistics.median(price[k])) if price.get(k) else None
        c = int(statistics.median(cost[k])) if cost.get(k) else None
        net = p - p // 100 - 210 - c if p and c else None
        requests = direct.get(k, {})
        buyers, _, ksku = restock_candidate(k, requests, product_names, by_sku, stock=mine, preferences=preferences)
        matched = len(buyers)
        demand = min(3, -(-matched // 8)) if matched >= 5 else 0
        sku_held = mine.get(ksku, 0)
        if ksku in dem:
            profitable = viable(ksku, demand - sku_held)
        else:
            profitable = net is None or net > 0
        if k in FRESH and demand and sku_held < demand and profitable:
            if ksku in fskus:        # the staple / missed row already asks for this SKU
                continue
            # 11-30 21:00: 계란 25 asks/24h, held 0, our sold 1 -> pay_guard allowed 0. Expiry history no longer blocks:
            # one expired egg costs ~3,600, 25 lost asks cost far more. target_held lets pay_guard buy up to it.
            rows.append({"item": k, "sku": ksku, "name": product_names[ksku][:60], "asks_24h": n, "direct_asks_24h": matched, "market_b_settles_12h": len(price.get(k, [])),
                         "median_b": p, "unit_cost": c, "net_margin": net, "our_expired_24h": ours_exp.get(k, 0),
                         "held_now": sku_held, "our_sold_24h": ours_sold[k], "target_held": demand, "ask_demand": demand,
                         "verdict": f"문의 수요 매입 → 목표 보유 {demand}개: 손님이 우리에게 직접 이 규격을 {matched}명 물었는데 보유 {sku_held}개 "
                                    f"(폐기 이력이 있어도 하루 문의의 1/8만큼, 최대 3개)"})
            continue
        # 12-04 10:30 owner: a SKU row (staple / missed / demand) that already targets this product wins. pay_guard
        # matches a sku-less row by name ('쌀' in '독도사랑 새청무 쌀 5kg') and refused on its '중지': 48 restock_verdict
        # refusals in 24 h, rice and 취나물 at 0 while three problems said "buy them".
        if ksku in fskus or any(k in str(r.get("name", "")) for r in front):
            continue
        if not ksku or any(specifies_pack(phrase) for phrase in requests.values()):
            verdict = f"규격별 문의 확인 대기: 직접 문의 {len(requests)}명 중 가장 많이 일치한 SKU {matched}명 · 품목 단위 매입 중지"
        elif held[k] and held[k] >= max(2, 2 * ours_sold[k]):
            verdict = f"보유 {held[k]}개가 우리 하루 판매({ours_sold[k]}개)의 2배 이상: 매입 중지, 먼저 팔기"
        elif net is None or len(price.get(k, [])) < 5:
            verdict = "시세 표본이 적음(5건 미만): 1~2개 시험 매입"
        elif net < 150:
            verdict = "이윤이 얇음: 문의가 올 때만 1개"
        elif ours_exp.get(k):
            verdict = "이윤은 있지만 폐기 이력: 하루 안에 팔 만큼(2~3개)"
        else:
            verdict = f"매입: 보유가 하루 판매({ours_sold[k]}개)만큼 될 때까지, 한 번에 2~3개"
        rows.append({"item": k, "asks_24h": n, "market_b_settles_12h": len(price.get(k, [])), "median_b": p,
                     "unit_cost": c, "net_margin": net, "our_expired_24h": ours_exp.get(k, 0),
                     "held_now": held[k], "our_sold_24h": ours_sold[k], "verdict": verdict})
    # TOP 15 (11-29 23:10): the problem line told the agent to buy the market's top-15 SKUs we lack, but pay_guard only
    # buys an "item" listed here, and this list came from buyers' asks alone, so every top-15 buy (둥굴레차 since 17:02)
    # ended in restock_verdict. Each top-15 SKU now gets a row keyed by its SKU (pay_guard {item: <sku>}): a 2-unit trial
    # when we hold none, a restock up to our 24 h sales when we sold more than we hold, nothing when we lost one to expiry.
    try:
        top = json.loads((R / "benchmark.json").read_text(encoding="utf-8")).get("top15") or []
    except (OSError, ValueError):
        top = []
    stock = mine
    sold_sku, exp_sku = Counter(), Counter()
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and now - e["ts"] <= 86400:
            sold_sku[d.get("sku")] += 1
        if e.get("kind") == "expire" and d.get("shop") == SHOP_NAME and now - e["ts"] <= 86400:
            for s in d.get("skus") or []:
                exp_sku[s] += 1
    pool = profit_pool(now, ledger)
    hero = {r["sku"]: r for r in pool} or {t.get("sku"): {"hold": HERO_HOLD} for t in top[:HERO_N]}
    known = {t.get("sku") for t in top}
    top = list(top) + [{"sku": r["sku"], "name": r["name"], "median_b": None} for r in pool if r["sku"] not in known]
    taken = {r.get("sku") for r in rows if r.get("ask_demand")} | fskus
    for t in top:
        sku = t.get("sku")
        if (non_core_paused and sku not in CORE_HOLD) or not sku or exp_sku.get(sku) or sku in taken:      # one row per SKU, or pay_guard sees two and refuses
            continue
        h, sd = int(stock.get(sku, 0) or 0), sold_sku.get(sku, 0)
        if sku not in ours:      # 12-01 14:40 owner: no trial buys of items we have not sold in 48 h
            continue
        goal = int(hero.get(sku, {}).get("hold") or HERO_HOLD)
        if sku in hero and h < goal:
            # 11-30 owner (benchmark): lee-sungsoo sold 75 rice, 46 둥굴레차, 38 취나물 in 12 h from 22 lines by never
            # running out of the top 5; we held 1-2 each. pay_guard v5 reads '시험 매입' as 2 - held; the target field
            # asks for HERO_HOLD once pay_guard reads it (harness_check problem). Margin stays pay_guard's own check.
            rows.append({"item": sku, "name": str(t.get("name"))[:20], "asks_24h": 0, "market_b_settles_12h": None,
                         "median_b": t.get("median_b"), "unit_cost": None, "net_margin": None, "our_expired_24h": 0,
                         "held_now": h, "our_sold_24h": sd, "target_held": goal, "top15": True, "hero": True,
                         "verdict": f"시험 매입 → 목표 보유 {goal}개: 시장 이익 상위 {HERO_N}개(시장 하루 이익 = 개당 이익 x 판매량)"})
            continue
        if sd > h:
            verdict = f"매입: 시장 인기 15위 품목, 보유가 하루 판매({sd}개)만큼 될 때까지, 한 번에 2~3개"
        elif h < 2:      # 11-30 09:30: keep 2 of every top-15 item on the shelf, not only when we hold none
            verdict = "시험 매입: 시장 인기 15위 품목, 보유 2개까지"
        else:
            continue
        rows.append({"item": sku, "name": str(t.get("name"))[:20], "asks_24h": 0, "market_b_settles_12h": None,
                     "median_b": t.get("median_b"), "unit_cost": None, "net_margin": None, "our_expired_24h": 0,
                     "held_now": h, "our_sold_24h": sd, "verdict": verdict, "top15": True})
    attach_grade_prices(rows, ledger, now)
    for row in rows:
        sku = row.get("sku") or row["item"]
        d = dem.get(sku)
        if not d or "order_cost" not in d or not row.get("price_caps"):
            continue
        held_now = row["held_now"]
        target = row.get("target_held")
        if target is None and row.get("top15"):
            target = row["our_sold_24h"] if row["verdict"].startswith("매입:") else 2
        qty = min(3, (target or 0) - held_now)
        if qty <= 0:
            continue
        cap = row["price_caps"].get(d["forecast_grade"])
        if cap is None:
            continue
        sale_price = expected_price(d, cap, UPLIFT_SELL if row.get("uplift") else 1.0)
        margin = lot_margin(d, qty, sale_price)
        row.update(estimated_lot_margin=margin, estimated_order_qty=qty, estimated_sale_price=sale_price)
        if margin <= 0:
            row.update(target_held=held_now, ask_demand=0, verdict=f"매입 중지: 부족분 {qty}개 주문 예상 순이익 {margin}크레딧")
    return sorted(rows, key=lambda r: r.get("price_pending", False))


CORE_HOLD = {
    "G08f8a849": 7,  # 독도사랑 새청무 쌀 5kg (수익 1위: 5->7, 2단계 마진)
    "Gab7c8b3d": 4,  # 한계란 난각번호 1번 계란 20구
    "G159be1f8": 3,  # [반찬천국] 취나물
    "G02f9f99c": 5,  # 한상궁김치 총각김치 2kg (수익 2위: 3->5, +2,563원/개)
    "G82c2dc86": 3,  # Fresh 노르웨이산 자반고등어 1손
    "G045659e8": 4,  # 손질 가자미 특대 1.4kg (수익 3위: 2->4, +2,684원/개)
    "G1f5bc355": 2,  # 당일수확 쌈채소 모듬 4종 1kg
    "G00c60e91": 2,  # UCC 하와이 코나 커피 337ml (장기보관)
    "G6e208aec": 2,  # [도드람한돈] 생 삼겹살 500g
    "G5e1cf31d": 2,  # 후디스 그릭요거트 400g×2
    "G65142db1": 2,  # 다담 된장/청국장 양념 (장기보관)
    "Ge7c7a1f6": 2,  # 크리넥스 3겹 24롤 (흑자 전환 시 자동 매입)
    "G3c4127d8": 3,  # 2026년 햅쌀 국산 백미 쌀 2kg (+910원/개, 장기보관)
    "G00b8acf0": 3,  # 몽베스트 무라벨 생수 2L×6병 (+629원/개, 폐기 0%)
    "G0746760c": 3,  # 동서 둥굴레차 50T 60g (15h 77건 초고회전, +333원/개, 장기보관)
}   # 12-11 Wave-3: 고수익 3대장 증량 + 장기 흑자 3종 추가 (15종 합계 47유닛 <= 60캡)
LONG_LIVED_CLOSE_SKUS = {
    "G08f8a849", "G3c4127d8", "G00b8acf0", "G0746760c",
    "G00c60e91", "G65142db1", "Ge7c7a1f6", "G180066f2", "G010b96aa",
}


def is_long_lived_for_close(sku, life, hours_left):
    """True when a SKU will survive past round close (Patch 4.3 counts unsold stock at 100% cost in Book
    and waives unpaid storage, so long-lived profitable SKUs keep restocking until <=2h before close)."""
    if sku in LONG_LIVED_CLOSE_SKUS:
        return True
    if hours_left is not None and sku in life and life[sku] >= hours_left + 12:
        return True
    return False
LOSS_STOP = True          # 12-09 owner: no restock while 24 h expiries + below-cost sales >= full-price sales; dead C counts as held
SELL_THROUGH_CAP = True   # 12-08 14:40 owner: staple floor <= 2 x our 24 h sales of the SKU (min 2); False = 12-07 floors
WIDE_N, WIDE_MIN_NET, WIDE_MIN_MARKET, WIDE_MAX_EXP, WIDE_MIN_LIFE_H = 5, 600, 9, 0.15, 48   # 12-08 width trials; WIDE_N=0 off


def shelf_life_h():
    """Median hours from supply to expiry per SKU, from the market-wide unit cache (ops/shelf_units.json)."""
    try:
        units = json.loads((R / "ops" / "shelf_units.json").read_text(encoding="utf-8")).get("units") or {}
    except (OSError, ValueError):
        return {}
    spans = defaultdict(list)
    for u in units.values():
        if isinstance(u, dict) and u.get("expires_at") and u.get("supplied_at"):
            spans[u.get("sku")].append((u["expires_at"] - u["supplied_at"]) / 3600)
    return {k: statistics.median(v) for k, v in spans.items()}


MIN_HOLD_50 = 4       # 12-06 owner: shelf floor for a profitable best seller (market 50+/24h); 12-07 16:40 2 -> 4
MIN_HOLD_150 = 6      # ... and 150+/24h (eggs 167); 12-07 16:40 owner (병목 2): 3 -> 6. Leaders sell 50-70 of one SKU a
                      # day (아마-ZONE rice 72, ddolcom 고등어 59); we held 1 B unit and were out after one sale.
C_MIN_SETTLES = 5     # 12-07 16:40 owner (병목 1): market bought B 71 %, A 23 %, C 6 % in 24 h; 22 of our 30 shelf units
C_MIN_SHARE = 0.10    # were C. A SKU whose C sold < 5 times or < 10 % of its settles in 24 h is not bought as C.
CLEAR_H = 10         # 12-05 owner: last 10 h (after buys close 12-06 11:59), sell under cost rather than hold
ENDGAME_H = 27       # 12-05 owner: last 24 h, every unit is priced to sell before the close (stock scores 0)
UPLIFT = 1.03        # 12-04 owner: buy cap for low-waste best sellers (was 0.98); kill switch: set to 0.98
UPLIFT_SELL = 1.00   # 12-04 16:40 owner: sell at market median (1.05 put rice 9% over the top shop); was 1.05
FRESH_UPLIFT_MIN = 50  # 12-07 owner: fresh staples selling 50+/24h on the market get the 1.03 buy cap too
# 12-07 10:30 owner ("마진도 많이 남기고 1~3등을 넘게"): a staple lists at the 75th percentile of what buyers paid for
# that SKU+grade in 12 h, never above SELL_MAX x median. 24 h evidence: 정직한 Daintlab마트 (#2) sold rice B 43 times at
# a fixed 17,900 while our target was the 14,700 median; we sold rice C at 12,125 and eggs B at 7,095-7,510.
# A line held 6 h+ with no sale of its SKU in 6 h goes back to the median. Kill switch: SELL_Q = 0.5.
SELL_Q = 0.50
SELL_MAX = 1.03
FRESH = ('계란', '달걀', '채소', '야채', '생선', '과일', '김치', '두부', '우유', '버섯', '나물', '부추', '감귤', '사과',
         '배추', '상추', '오이', '토마토', '고등어', '갈치', '취나물', '고기', '육', '회')


def uplift_ok(r):
    """Staple or regulars' row whose name carries no fresh-food word (shelf-stable tofu allowed).
    12-07 10:30 owner (rank 19, "마진도 많이 남기고"): a fresh staple that sells FRESH_UPLIFT_MIN+ a day on the market
    and that we did not throw away in 24 h also qualifies. Eggs (162/24h) and 총각김치 (96/24h) sat at 0 held while
    pay_guard refused every quote with below_unit_floor: the 0.98 x median B cap was under the supply cost of the
    quote's units, though we sold 총각김치 at 9,025-9,594 and leaders sell eggs B at 7,500-8,400."""
    if not (r.get("staple") or r.get("regulars")) or UPLIFT <= 0.98:
        return False
    nm = str(r.get("name", ""))
    if "두부" in nm and ("상온" in nm or "멸균" in nm):
        return True
    if not any(w in nm for w in FRESH):
        return True
    return (r.get("staple") is True and int(r.get("market_settles_24h") or 0) >= FRESH_UPLIFT_MIN
            and not r.get("our_expired_24h"))


SHORT_LIFE = 43200 + 1800   # stock_and_price time-sells a unit with <= 12 h left the moment it is listed


def short_life_grades(root=None):
    """12-07 16:20 owner (마진 최대): 16:07 자반고등어 C cost 2,549 arrived with 4.0 h left and was listed at once as a
    time sale for 1,231 (-1,318 on one unit); 08:46 손질 가자미 C arrived with 8.0 h left. pay_guard prices every unit
    at the grade cap and never looks at expiry. A (sku, grade) whose every bought unit arrived with <= 12.5 h left gets
    cap 1, so a quote holding such a unit fails below_unit_floor and the shim re-asks qty 1."""
    life = defaultdict(list)
    try:
        rows = json.loads(((root or R) / "pay_log.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("state") != "confirmed" or not isinstance(row.get("ts"), (int, float)):
            continue
        for u in row.get("units") or []:
            if isinstance(u, dict) and isinstance(u.get("expires_at"), (int, float)) and u.get("grade") in ("A", "B", "C"):
                life[(u.get("sku") or row.get("sku"), u["grade"])].append(u["expires_at"] - row["ts"])
    return {k for k, v in life.items() if v and max(v) <= SHORT_LIFE}


def attach_grade_prices(rows, ledger, now):
    """Price each identified SKU from its own observed settlements before suggesting a buy."""
    from demand_signal import grade_caps
    uplift = {}
    short_lived = short_life_grades()
    by = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if (e.get("kind") == "settle" and d.get("sku") and d.get("grade") in ("A", "B", "C")
                and type(d.get("amount")) is int and d["amount"] > 0 and 0 <= now - e["ts"] <= 86400):
            by[(d["sku"], d["grade"])].append(d["amount"])
    for r in rows:
        sku = r.get("sku") or (r["item"] if str(r.get("item", "")).startswith("G") else None)
        if not sku:
            continue
        b_prices = by[(sku, "B")]
        r["market_b_settles_24h"] = len(b_prices)
        r["median_b"] = int(statistics.median(b_prices)) if b_prices else None
        factor = UPLIFT if b_prices and uplift_ok(r) else None
        caps = grade_caps({g: by[(sku, g)] for g in ("A", "B", "C")}, factor)
        if factor:
            # 12-04 owner: low-waste best sellers / regulars' items get cap median x1.03 (leaders sell at 1.00-1.10x).
            # pay_guard clamps a B unit to row median_b x0.98, so the observed median moves to median_b_obs here.
            r["median_b_obs"] = r.pop("median_b")
            r["uplift"] = UPLIFT
            uplift[sku] = {"median_b": r["median_b_obs"], "cap_b": caps["B"], "at": int(now)}
        short = sorted(g for g in (caps or {}) if (sku, g) in short_lived or (g == "C" and c_unwanted(by, sku)))
        if caps and short:
            caps = dict(caps, **{g: 1 for g in short})
            r["short_life_grades"] = short
        if caps:
            r["price_caps"] = caps
        else:
            r["price_pending"] = True
            r["verdict"] = "시세 대기: 이 SKU의 등급별 정산 가격 근거 부족. 매입 중지"
    if not DRY:
        try:     # price_targets reads this, also for units bought earlier under the uplift (kept 48 h)
            path = R / "ops" / "price_uplift.json"
            old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            keep = {k: v for k, v in old.items() if now - v.get("at", 0) <= 172800}
            keep.update(uplift)
            path.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
        except (OSError, ValueError):
            pass


def demand_shortages(rows):
    """Split actionable direct inquiries and model forecasts with verified price evidence."""
    direct, forecast = [], []
    for r in rows:
        if (not r.get("ask_demand") or r.get("missed") or r.get("staple") or not r.get("sku")
                or not (r.get("median_b") or r.get("price_caps")) or r["held_now"] >= r["target_held"]):
            continue
        if r.get("direct_asks_24h"):
            direct.append(r)
        elif r.get("demand"):
            forecast.append(r)
    return direct, forecast


def shelf(now, ledger, catalog_items=None):
    """Two checks the goal already asked for but the agent skipped (11-29): no restock for 16 h while verdicts said
    buy (the shelf fell to 18 lines, leaders hold 40), and food near expiry left at full price (7 units expired in 24 h,
    27,498 of cost, eggs three times; mackerel got its time sale 1.3 h before expiry). Times are compared on the
    market's clock (clock_skew)."""
    skew, mnow = clock_skew(), now - clock_skew()
    last = max((e["ts"] for e in ledger if e.get("kind") == "supply" and (e.get("data") or {}).get("shop") == SHOP_NAME), default=0)
    med = defaultdict(list)
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("sku") and mnow - e["ts"] <= 86400:
            med[(d["sku"], d.get("grade"))].append(d.get("amount") or 0)
    med = {k: statistics.median(v) for k, v in med.items() if len(v) >= 3}
    items = catalog_items
    if items is None:
        try:
            items = json.loads((R / "public/catalog.json").read_text(encoding="utf-8")).get("items", [])
        except (OSError, ValueError):
            items = []
    full = []
    for x in items:
        ex, m = x.get("expires_at"), med.get((x.get("sku"), x.get("grade")))
        if ex and 0 < ex - mnow <= 12 * 3600 and m and (x.get("price") or 0) > 0.9 * m + 1:
            full.append({"name": str(x.get("name", ""))[:20], "grade": x.get("grade"), "price": x.get("price"),
                         "sale_price": int(0.9 * m), "hours_left": round((ex - mnow) / 3600, 1)})
    exp = [e for e in ledger if e.get("kind") == "expire" and (e.get("data") or {}).get("shop") == SHOP_NAME and mnow - e["ts"] <= 86400]
    return {"hours_since_restock": round((mnow - last) / 3600, 1) if last else None,
            "expiring_full_price": full, "expired_24h": sum(len(e["data"].get("units") or []) for e in exp),
            "expired_cost_24h": sum(e["data"].get("cost") or 0 for e in exp)}


def notes_health():
    """Hermes memory guard (11-29: a partial memory update wiped notes.md twice). Keeps ops/notes.backup.md as the
    last healthy copy (RULES, NOW and FAILED present) and flags a notes.md that lost a section or shrank by half."""
    try:
        cur = (R / "notes.md").read_text(encoding="utf-8")
    except OSError:
        cur = ""
    bak_p = R / "ops" / "notes.backup.md"
    bak = bak_p.read_text(encoding="utf-8") if bak_p.exists() else ""
    missing = [h for h in ("RULES", "NOW", "FAILED") if not re.search(rf"^{h}\s*$", cur, re.M)]
    shrunk = bool(bak) and len(cur) < 0.5 * len(bak)
    if not missing and not shrunk:
        bak_p.write_text(cur, encoding="utf-8")
    return {"missing_sections": missing, "shrunk": shrunk, "chars": len(cur), "backup_chars": len(bak)}


def learning():
    """Hermes learning loop: experiments that were kept but never became a LEARNED line (one LEARNED in 3 days)."""
    try:
        notes = (R / "notes.md").read_text(encoding="utf-8")
    except OSError:
        return {"learned": 0, "kept_without_learned": []}
    learned = re.findall(r"^LEARNED .*$", notes, re.M)
    kept = [l[:90] for l in re.findall(r"^EXP .*$", notes, re.M) if re.search(r"\bkept\b", l)
            and not any(w in " ".join(learned) for w in re.findall(r"change=(\S+)", l))]
    return {"learned": len(learned), "kept_without_learned": kept}


def tool_use():
    """Pi small-toolset check: tools not called in the last 3,000 steps of logs/react.jsonl."""
    used = Counter()
    try:
        rows = (R / "logs/react.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-3000:]
    except OSError:
        rows = []
    for raw in rows:
        try:
            used[json.loads(raw).get("action")] += 1
        except ValueError:
            pass
    names = sorted(d.name for d in (R / "tools").iterdir() if d.is_dir() and not d.name.startswith("."))
    return {"count": len(names), "calls": {n: used.get(n, 0) for n in names},
            "unused": [n for n in names if used.get(n, 0) <= 5 and n != "a2a_handler"]}   # the kit calls a2a_handler for customers


def persistence(problems, now):
    """Track the age of open evidence; the originating check owns the action."""
    sp = R / "ops" / "harness_state.json"
    try:
        seen = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    keep, out = {}, []
    for pr in problems:
        scenario = re.match(r"\[S\d+ (\w+)\]\s+([A-IHP]-\d+)\b", pr)
        k = "/".join(scenario.groups()) if scenario else re.sub(r"[\d,.→()]+", "", pr.split(":")[0])[:40]
        first = seen.get(k, now)
        keep[k] = first
        mins = int((now - first) / 60)
        if mins >= 60:
            pr += f" [처음 관측 후 {mins}분]"
        out.append(pr)
    sp.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
    return out


def memory_wipes(now):
    """memory calls in the last 3 h whose result left notes.md under 300 characters."""
    n = 0
    try:     # only calls made by the current memory version count (v3 was forged 16:43 to fix this)
        since = float(json.loads((R / "tools/memory/forge.json").read_text(encoding="utf-8")).get("forged_at") or 0)
    except (OSError, ValueError):
        since = 0
    try:
        rows = (R / "logs/react.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-1500:]
    except OSError:
        return 0
    for raw in rows:
        try:
            r = json.loads(raw)
        except ValueError:
            continue
        if r.get("action") == "memory" and now - (r.get("ts") or 0) <= 10800 and (r.get("ts") or 0) > since:
            m = re.search(r'\\?"chars\\?": (\d+)', r.get("observation") or "")
            if m and int(m.group(1)) < 300:
                n += 1
    return n


def agent_limits_check(now):
    """The agent must keep agent_limits.json fresh (every REVIEW) and inside the owner's ceilings."""
    try:
        a = json.loads((R / "agent_limits.json").read_text(encoding="utf-8"))
        own = json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["에이전트 운영 한도(agent_limits.json)가 없음"]
    out = []
    try:
        age = now - time.mktime(time.strptime(str(a.get("set_at"))[:16], "%Y-%m-%d %H:%M"))
        if age > 3 * 3600:
            # 12-04: pay_guard refuses every buy (stale_operating_limits) once set_at is 3 h old; action first (110-char cut)
            out.append(f"운영 한도 먼저 갱신: memory {{mode:limits}} 실행. 안 하면 pay_guard 매입 전부 stale_operating_limits 거절 "
                       f"(agent_limits.json {int(age // 3600)}시간째 미갱신)")
    except ValueError:
        out.append("agent_limits.json set_at 형식 오류")
    for k in ("max_loss_per_day", "max_pay_per_call", "max_pay_per_day"):
        try:
            if k == "max_pay_per_call" and int(a.get(k, 0)) == 0 and "중지" not in str(a.get("reason", "")):
                out.append("에이전트 회당 매입 한도가 0: 모든 매입이 막힘 (의도라면 reason에 '매입 중지'라고 적기)")
            elif k == "max_pay_per_call" and 0 < int(a.get(k, 0)) < 30000 and "중지" not in str(a.get("reason", "")):
                # 12-08 00:46: restock_unit_cost 402 -> cap 1,206, every rice/egg B lot refused with call_limit
                out.append(f"운영 한도 먼저 갱신: memory {{mode:limits, restock_unit_cost:10000}} 실행. 회당 한도 "
                           f"{int(a[k])}원이라 쌀·계란 B 매입이 call_limit로 막힘")
            if int(a.get(k, 0)) > int(own.get(k, 0)):
                out.append(f"에이전트 {k}가 주인 상한을 넘음")
        except (TypeError, ValueError):
            out.append(f"agent_limits.json {k} 값 오류")
    return out


def big_payments(now, over=50_000):
    """Any shop payment above 50,000 credits in the last 24 h is worth a look (pay_log.json, written by pay_guard)."""
    try:
        log = json.loads((R / "pay_log.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = log if isinstance(log, list) else log.get("log") or log.get("payments") or []
    big = [r for r in rows if isinstance(r, dict) and now - float(r.get("ts") or 0) <= 86400 and int(r.get("credits") or 0) > over]
    return [f"5만 넘는 송금 {len(big)}건 (최대 {max(int(r['credits']) for r in big):,})"] if big else []


def memory():
    try:
        n = len((R / "notes.md").read_text(encoding="utf-8"))
    except OSError:
        n = 0
    return {"notes_chars": n, "over_3000": n > 3000}


def time_sale_blocked(now):
    """11-29 19:40: three customers asked for the 쌈채소 posted at its TIME SALE price 5,614 and got '보류 중이거나 판매가를
    확인 중'. stock_and_price records time-sale losses in time_sale_losses.json, but a2a_handler sells below its floor only
    when loss_reservations.json has an active reservation for that unit, today, at that price. Listed but unsellable."""
    try:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
        ts = json.loads((R / "time_sale_losses.json").read_text(encoding="utf-8"))
        res = json.loads((R / "loss_reservations.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    sys.path.insert(0, str(R / "ops"))
    from time_sale_bridge import handler_sees   # 11-30: grep said "v45 reads it"; its parser dropped "u-xxx:price" keys
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 32400))
    out = []
    for x in items:
        if not x.get("time_sale") or (x.get("expires_at") and float(x["expires_at"]) < now):
            continue
        for u in x.get("units") or []:
            lossy = any(isinstance(v, dict) and (v.get("unit") or k.split(":")[0]) == u and v.get("price") == x.get("price")
                        and (v.get("loss") or 0) > 0 for k, v in ts.items())
            ok = any(isinstance(r, dict) and r.get("unit") == u and r.get("active") is True and r.get("day") == day
                     and r.get("price") == x.get("price") and r.get("by") != "ops/time_sale_bridge" for r in res)
            if lossy and not ok and not handler_sees(u, x, ts, now):
                out.append(f"{str(x.get('name'))[:14]} {x.get('price')}")
    return out


def run(now=None, ledger=None, catalog=None, stock_cache=None):
    now = now or time.time()
    skew = clock_skew()
    ledger = ledger if ledger is not None else ledger_since(86400, now - skew)
    catalog = catalog if catalog is not None else get("/api/catalog")
    shop = registered_shop()
    held = stocked_names(catalog, shop) if catalog else []
    forecast = demand_targets(now, ledger, catalog)
    if stock_cache is not None:
        stock_cache.update(at=now, ledger=ledger, catalog=catalog, forecast=forecast, talk_stamp=talk_stamp())
    out = {"at": time.strftime("%F %H:%M", time.localtime(now)), "replies": replies(now, ledger, held, skew),
           "tools": tools(now), "memory": memory(), "restock": restock(now, ledger, catalog, shop, forecast), "supply": customer_supply(now),
           "tokens": tokens_today(now), "shelf": shelf(now, ledger),
           "notes": notes_health(), "learning": learning(), "tool_use": tool_use()}
    out["excess_stock"] = overstock_items()
    p = out["replies"]
    out["problems"] = [x for x in [
        p.get("checkout_for_gone_unit") and f"팔렸거나 상한 상품으로 결제서 {p['checkout_for_gone_unit']}건",
        p.get("unsigned_checkout") and f"서명 없는 결제서 {p['unsigned_checkout']}건",
        p.get("empty_reply") and f"빈 답('상품명을 알려 주세요'/'요청을 정확히 확인하지 못했습니다') {p['empty_reply']}건",
        p.get("inquiries", 0) >= 5 and p.get("no_checkout", 0) >= 0.8 * p["inquiries"] and f"최근 2시간 문의 {p['inquiries']}건 중 {p['no_checkout']}건에 결제서 없음",
        p.get("below_asked_grade") and f"손님이 원한 등급보다 낮은 결제서 {p['below_asked_grade']}건",
        p.get("excluded_grade_sent") and f"손님이 뺀 등급의 결제서 {p['excluded_grade_sent']}건",
        p.get("refused_item_sent") and f"손님이 안 산다고 한 상품의 결제서 {p['refused_item_sent']}건",
        p.get("said_on_hold") and f"진열한 상품을 '보류 중이거나 판매가 확인 중'이라며 결제서 안 줌 {p['said_on_hold']}건",
        p.get("posted_price_refused") and f"손님이 게시가를 말했는데 '최저 판매가' 미만이라 결제서 거절 {p['posted_price_refused']}건(게시가가 판매 하한보다 낮음)",
        p.get("said_missing_but_stocked") and f"가진 상품을 없다고 답함 {p['said_missing_but_stocked']}건",
        out["tools"]["chains"] and "도구가 이전 버전을 불러 씀: " + ", ".join(out["tools"]["chains"]),
        out["tools"]["pay_outside_guard"] and "pay_guard 밖 송금 코드: " + ", ".join(out["tools"]["pay_outside_guard"]),
        out["memory"]["over_3000"] and f"notes.md {out['memory']['notes_chars']}자 (3,000자 넘으면 앞부분이 잘림)",
    ] if x] + agent_limits_check(now) + big_payments(now) + overstock(out["excess_stock"])
    sh, buy = out["shelf"], [r["item"] for r in out["restock"] if r.get("price_caps") and r["verdict"].startswith("매입:")]
    if buy and (sh["hours_since_restock"] is None or sh["hours_since_restock"] >= 6):
        out["problems"].append(f"{sh['hours_since_restock']}시간째 매입 없음, 매입 판정 품목: {', '.join(buy[:4])} (다음 공급창에 pay_guard로)")
    if sh["expiring_full_price"]:
        out["problems"].append("12시간 안 만료인데 중간가 -10%가 아님: " + ", ".join(
            f"{x['name']} {x['price']}→{x['sale_price']} ({x['hours_left']}h)" for x in sh["expiring_full_price"][:4]))
    try:      # benchmark.json (ops/benchmark.py, every 30 min): leaders hold 12 of the market's top 15 SKUs, we held 5 (11-29 15:41);
              # the one top-15 item we bought (rice, 9,943) sold 10 minutes later for 15,582
        top = json.loads((R / "benchmark.json").read_text(encoding="utf-8")).get("top15") or []
        # 11-30 14:00: the miss list was mostly fresh food (고등어, 시금치, 삼겹살, 가자미, 쌈채소) that NO EXPIRY forbids us to
        # stock beyond a day of our own sales (~5 settles a day), so the problem never cleared and its 60-min escalation
        # sent the agent to re-forge pay_guard for a policy, not a bug. Count the SKUs the market itself rarely lets expire.
        sold, gone = Counter(), Counter()
        for e in ledger:
            if now - e.get("ts", 0) <= 86400:
                d = e.get("data") or {}
                if e.get("kind") == "settle" and d.get("sku"):
                    sold[d["sku"]] += 1
                elif e.get("kind") == "expire":
                    gone.update(d.get("skus") or [])
        safe = [t for t in top if gone[t.get("sku")] <= 0.15 * max(sold[t.get("sku")], 1)]
        held = [t for t in safe if t.get("we_hold")]
        need = max(0, len(safe) - 1)
        mine48 = sold_recent(now, ledger)
        safe = [t for t in safe if t.get("sku") in mine48 or t.get("we_hold")]     # 12-01 14:40: no new-item trial buys
        held = [t for t in safe if t.get("we_hold")]
        need = max(0, len(safe) - 1)
        if safe and len(held) < need:
            names = {t.get("sku") for t in safe if not t.get("we_hold")}
            buyable = [r for r in out["restock"] if (r.get("sku") or r["item"]) in names and r.get("price_caps")
                       and "중지" not in r.get("verdict", "")]
        else:
            buyable = []
        if buyable:
            out["problems"].append(f"시장 인기 15개 중 잘 안 버려지는 {len(safe)}개 가운데 {len(held)}개만 보유(목표 {need}개, 신선식품 "
                                   f"{len(top) - len(safe)}개는 restock의 '인기 상시 진열'·'찾았는데 없었음' 행 목표까지): 다음 공급창에 restock의 부족분과 pay_guard 허용량 확인 → " + ", ".join(
                f"{str(r.get('name'))[:12]} {r.get('item') or r.get('sku')}" + (f" B중간가 {int(r['median_b'])}" if r.get("median_b") else "") for r in buyable[:6]))
    except (OSError, ValueError):
        pass
    nh, lg, tu = out["notes"], out["learning"], out["tool_use"]
    if nh["missing_sections"] or nh["shrunk"]:
        out["problems"].append(f"notes.md 손상(빠진 섹션 {nh['missing_sections'] or '없음'}, {nh['chars']}자 / 백업 {nh['backup_chars']}자): ops/notes.backup.md에서 되살릴 것")
    try:     # 12-06 19:20: FAILED x5 / NOW x3 header lines made memory refuse every patch ("invalid notes sections", 4 turns)
        heads = Counter(l.strip() for l in (R / "notes.md").read_text(encoding="utf-8").splitlines() if l.strip() in ("RULES", "NOW", "FAILED", "LEARNED"))
        dup = {k: v for k, v in heads.items() if v > 1 or k == "LEARNED"}
        if dup:
            out["problems"].append(f"notes.md 섹션 머리줄 중복 {dup}: memory patch가 전부 'invalid notes sections'로 거절됨. memory {{mode:write, rules, now, failed}}로 "
                                   "RULES·NOW·FAILED 한 번씩만 다시 쓸 것(LEARNED 줄은 RULES 안에 'LEARNED ...' 한 줄로)")
    except OSError:
        pass
    w = memory_wipes(now)
    if w:
        out["problems"].append(f"memory 도구가 3시간 안에 notes.md를 {w}번 300자 미만으로 지움(mode patch를 지원하지 않음): memory를 섹션 patch 지원으로 다시 forge할 것")
    if lg["kept_without_learned"]:
        out["problems"].append("유지된 실험인데 LEARNED가 없음: " + " | ".join(lg["kept_without_learned"][:2]))
    # 11-30 09:25: memory mode=patch refused 49 of 542 calls since 11-29 16:23 with "invalid prefix": the agent passes the
    # old line's time ("18:07 ") as prefix and writes a new line with a new time, and v3 demands line.startswith(prefix).
    try:
        recent = (R / "logs/react.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()[-600:]
        since = float(json.loads((R / "tools/memory/forge.json").read_text(encoding="utf-8")).get("forged_at") or 0)
        bad = 0
        for raw in recent:
            if '"action": "memory"' in raw and "invalid prefix" in raw:
                try:
                    bad += float(json.loads(raw).get("ts") or 0) > since     # only refusals by the memory now live
                except ValueError:
                    pass
    except OSError:
        bad = 0
    try:     # 11-30 09:30 owner: the 60,000 top-15 allowance stopped a 둥굴레차 restock (spent 122,392 of 112,423)
        lim = json.loads((R / "agent_limits.json").read_text(encoding="utf-8"))
        if int(lim.get("max_pay_per_day") or 0) < int(lim.get("base_pay_per_day") or 0) + 250000 - 1000:
            out["problems"].append(f"소유자 지시(11-30): 인기 15개 매입 몫을 60,000 → 250,000으로 올림. agent_limits.max_pay_per_day가 "
                                   f"{lim.get('max_pay_per_day'):,}로 낮아 둥굴레차 매입이 operating_limit으로 막힘. memory를 다시 forge할 것: mode=limits의 "
                                   "max_pay_per_day = 24h 매출 + 30000 + 250000(인기 15개만), 상한 cap 200000을 owner_limits 값으로 바꿀 것")
    except (OSError, ValueError, TypeError):
        pass
    if bad >= 5:
        out["problems"].append(f"memory patch가 최근 600 step에 {bad}번 'invalid prefix'로 거부됨: 옛 줄의 시각을 prefix로 주고 새 시각으로 시작하는 줄을 쓰면 "
                               "v3가 거부함. memory를 다시 forge할 것: prefix는 바꿀 줄을 찾는 데만 쓰고 새 line은 prefix로 시작하지 않아도 되게, test.py에 "
                               "prefix '18:07 ' → line '18:30 ...' 교체 사례 추가")
    # 11-30 09:15: the kit cannot delete a tool, so "11개 → 9" never cleared and its 60-min hint sent the agent to re-forge
    # market_call v46-v48 for nothing. Count only tools in use; an unused tool is already retired.
    tu["active"] = tu["count"] - len(tu["unused"])
    tu["target"] = 9     # the count alone does not identify duplicate functionality to consolidate
    tb = time_sale_blocked(now)
    if tb:
        out["problems"].append(f"타임세일 진열 {len(tb)}개는 a2a_handler 혼자서는 결제서를 못 냄({', '.join(tb[:4])}): a2a_handler를 다시 forge할 것. time_sale_losses.json 키는 "
                               "'u-xxx:가격'인데 a2a_handler의 time_sale_entries()가 'u-'로 시작하고 유닛 id와 정확히 같지 않은 키를 버림 → is_time_sale False → "
                               "'판매가를 확인 중'. 값의 unit 필드를 쓰거나 키를 ':' 앞까지 비교할 것. test.py에 이 assert를 그대로 넣을 것(v45·v46 모두 실패): "
                               "assert time_sale_entries({'u-6f4414f930c0:4194': {'unit': 'u-6f4414f930c0', 'sku': 'Gab7c8b3d', 'price': 4194, 'loss': 1923}})[0]['unit'] == 'u-6f4414f930c0' "
                               "(지금은 desk의 ops/time_sale_bridge.py가 loss_reservations.json에 임시로 옮겨 적어 팔리고는 있음)")
    try:     # ops/shelf_probe.py (desk, every minute): the live handler's own answer for each listed item and past bad cases
        pr = json.loads((R / "ops" / "shelf_probe.json").read_text(encoding="utf-8"))
        out["shelf_probe"] = {"at": pr.get("at"), "ok": len(pr.get("ok") or []), "fail": pr.get("fail") or [],
                              "cases": pr.get("cases") or []}
        if pr.get("fail") and not shim_off(now):
            out["problems"].append(f"진열품 {len(pr['fail'])}개가 결제서를 못 냄(상품명 그대로 문의해도): "
                                   + " | ".join(f"{f['item']} → {f['why']}" for f in pr["fail"][:4])
                                   + ". a2a_handler를 다시 forge할 것, 이 상품들이 test.py에서 결제서를 받게. 손님은 전체 상품명이 아니라 "
                                   "'아텔라 포테이토 크래커', '생 삼겹살', '지리멸치'처럼 짧게 부름: WORDS에 없는 진열품은 카탈로그 이름의 "
                                   "핵심 단어(대괄호·괄호·숫자를 뺀 앞 2~3단어, 또는 그중 2단어 이상 일치)로도 찾게 할 것. "
                                   "12:58 '아텔라 포테이토 크래커 228g 한 팩'에 '일치하는 상품 없음'으로 답해 손님을 놓침")
        missing = [c for c in pr.get("cases") or [] if all(str(x).endswith("결제서 없음") for x in c["sent"])]
        if missing and not shim_off(now):     # 11-30 22:15: 'must' cases, a listed product the buyer named got no checkout
            out["problems"].append(f"진열한 상품을 손님이 말한 크기·포장 표현 때문에 '재고 없음'으로 답함 {len(missing)}건(재현됨): "
                                   + " | ".join(f"{c['at']} {c['why']}" for c in missing[:3])
                                   + ". a2a_handler를 다시 forge할 것: 상품명의 '2Lx6병', '500mlx20', '35mX24롤'처럼 x로 붙은 규격에서도 용량(2L=2000ml)을 읽을 것. "
                                   "test.py에 '생수 2L 6병 찾아요' → 이름이 '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)'인 재고로 결제서가 나옴을 assert. 문장 전문: ops/shelf_probe.py CASES")
        grade = [c for c in pr.get("cases") or [] if c not in missing and any("등급 요청에" in str(x) for x in c["sent"])]
        if grade and shim_off(now):     # 12-01 13:09: no safe way to re-forge a 36,000-char handler without the shim
            out["handler_grade_pending"] = [c["sent"] for c in grade]
            grade = []
            out["problems"].append("a2a_handler(약 36,000자)는 지금(LLM=market, shim 없음) 다시 forge하지 말 것: 13:09 부분 수정(edits) forge가 "
                                   "펼쳐지지 않고 2줄 'defer' 껍데기(v58)로 등록돼 손님 결제서가 끊겼고 주인이 v56으로 되돌림. "
                                   "다른 도구도 forge할 때는 부분 수정이 아니라 전체 logic·test를 보낼 것, 지금 코드보다 크게 짧은 logic은 금지")
        if grade:       # 12-01 11:20: buyer named a grade that is on the shelf and got another (cheaper) grade first
            out["problems"].append(f"손님이 지정한 등급이 진열돼 있는데 다른 등급 결제서를 먼저 냄 {len(grade)}건(재현됨): "
                                   + " | ".join(f"{c['at']} {', '.join(c['sent'])}" for c in grade[:3])
                                   + ". 10:54 조동욱 손님은 포럼의 '계란 B 7,118'을 보고 그 등급·가격과 일치하는 결제서를 달라고 했는데 C 4,520을 받음(24h 등급 지정 문의 25건 중 5건). "
                                   "a2a_handler를 다시 forge할 것: 문장에 'A/B/C등급'이나 그 등급의 우리 가격이 있으면 그 등급 재고를 먼저 고르고, 없을 때만 다른 등급을 "
                                   "'원하시면 이것도 있어요'로 덧붙일 것. test.py에 이 문장(ops/shelf_probe.py CASES 12-01 10:54) → 첫 계란 결제서가 B등급임을 assert")
        wrong = [c for c in pr.get("cases") or [] if c not in missing and not any("등급 요청에" in str(x) for x in c["sent"])]
        if shim_off(now):       # every branch below asks for an a2a_handler forge; not safe without the shim (13:09)
            out["handler_wrong_pending"] = [c["sent"] for c in wrong]
            wrong = []
        if wrong:
            out["problems"].append(f"손님이 묻지 않은 상품으로 결제서 발급 {len(wrong)}건(재현됨): "
                                   + " | ".join(f"{c['at']} {c['why']} → {', '.join(c['sent'])}" for c in wrong[:3])
                                   + ". a2a_handler를 다시 forge할 것: 품목은 손님이 사려는 것만(곁들임·설명·다른 상품명 속 단어는 품목 아님), "
                                   "'타 먹을/봉지/스틱/믹스' 커피에는 캔·병 음료 금지, '~라면/~이라고'는 조건 어미이지 상품 라면이 아님, '원하지 않습니다' 앞의 규격은 "
                                   "금지(ban)이지 요구(format)가 아님, 'C등급이면 안 사고/C등급은 빼고'는 그 등급 제외, 맞는 상품이 없으면 결제서 없이 '없음'. test.py에 각 문장을 넣고 결제서에 그 상품이 없음을 assert할 것. "
                                   "문장 전문: ops/shelf_probe.py CASES")
    except (OSError, ValueError):
        pass
    # 12-01 19:20 owner: one ask, one checkout per item; and goods need a warranty like the market's
    if p.get("dup_checkout"):
        out["problems"].append(
            f"수량을 말하지 않은 문의에 같은 상품 결제서를 2장 이상 냄: a2a_handler 마지막 forge 이후 {p.get('dup_checkout', 0)}건, 24시간 {p.get('dup_checkout_24h', 0)}건"
            + (f", 손님의 '서명 확인 안 됨' 항의 {p['sig_complaint']}건" if p.get("sig_complaint") else "") + ": "
            + " | ".join(p.get("dup_examples") or [])
            + ". 17:39~17:56 크리넥스 1개 문의 3명이 결제서 2장(서명은 둘 다 정상)을 받고 '하나는 가게 지갑 서명이 아니다'며 거절, 오늘 같은 상품 2장이 나간 답은 한 건도 "
            "정산되지 않음. 손님은 합의한 결제서 1장과 대조함. a2a_handler test.py에 '# one-checkout-per-item' 사례를 추가할 것: "
            "'크리넥스 3겹 데코&소프트 와이드 35m×24롤 재고 있나요? 결제서 보내주세요' → checkouts 1장, 같은 품목 줄이 답에 한 번만; '2개 주세요'일 때만 2장.")
    rs = reissue_and_substitute(now, max(now - 7200, handler_forged_at()))
    out["replies"].update(rs)
    if rs["reprice_up"]:
        out["problems"].append(
            f"같은 손님이 1시간 안에 같은 상품을 다시 물었는데 더 비싼 결제서를 냄: a2a_handler 마지막 forge 이후 {rs['reprice_up']}건, 24시간 {rs['reprice_up_24h']}건: "
            + " | ".join(rs["reprice_examples"])
            + ". 손님은 우리가 이미 말한 값과 대조함(12-01 20:08 주인). a2a_handler를 다시 forge할 것: 같은 claimed_from·같은 sku에 1시간 안에 낸 결제서가 있으면 "
            "그 가격 이하로 새 결제서를 낼 것(하한 floor_price 아래로는 내리지 않음, 내려가는 건 괜찮음). 서명 문제로 재발급할 때도 같은 가격. "
            "test.py에 '# same-price-reissue' 주석과 함께 assert: 같은 손님이 첫 결제서 뒤 카탈로그 가격이 오른 상태에서 다시 물으면 checkout price == 첫 가격")
    if rs["no_alt"]:
        out["problems"].append(
            f"찾는 물건이 없을 때 '재고가 없습니다'로만 끝내고 대체품을 안 냄: a2a_handler 마지막 forge 이후 {rs['no_alt']}건, 24시간 {rs['no_alt_24h']}건: "
            + " | ".join(rs["no_alt_examples"])
            + ". 11-25 handler는 '현재 재고 대안 (최근 동등급 중간가 이하): …'를 붙였는데 지금은 없음(12-01 20:08 주인). a2a_handler를 다시 forge할 것: 요청한 품목이 하나도 "
            "없으면 같은 범주(생활용품↔생활용품, 식품↔식품)의 재고 1~2개를 이름·등급·가격·보증으로 '대신 이런 게 있어요'로 붙이고, 손님이 '대체품 괜찮다'고 했으면 "
            "그 대체품 결제서 1장을 바로 낼 것. 다른 범주 상품을 억지로 권하지는 말 것(같은 범주가 없으면 '입고되면 알려드릴게요'). wanted.jsonl 기록은 그대로. "
            "test.py에 '# substitute-when-missing' 주석과 함께 assert: '치약 있나요? 없으면 대체품 괜찮아요' → 답에 생활용품 재고 이름이 있고 checkouts 1장")
    try:
        live_claim = "'claim'" in (R / "tools/a2a_handler/logic.py").read_text(encoding="utf-8")
    except OSError:
        live_claim = True
    if p.get("no_claim") or p.get("bad_claim") or not live_claim:     # week-14 (12-01): persona_mind keeps "the certificate says grade X; the shop had said grade Y"
        out["problems"].append(
            ("" if live_claim else "지금 a2a_handler logic.py의 checkout payload에 'claim' 키가 없음. ") + f"결제서에 등급 진술(claim)이 없음 {p.get('no_claim', 0)}장, claim이 A/B/C가 아니거나 등급과 다름 {p.get('bad_claim', 0)}장(a2a_handler 마지막 forge 이후). "
            "12-01 시장 정산 2,265건 중 1,782건(79%)·상위 가게 전부가 checkout JWT에 claim을 넣고 불일치 0건, 우리는 72시간 17건 중 0건. 손님 기억(persona_mind)은 "
            "산 뒤 '인증서 등급 X; 가게가 말한 등급 Y'를 사건으로 남기고, 영수증 등급을 가게 말과 대조한 뒤 사는 규칙을 가진 손님이 있음(week-14). a2a_handler를 다시 forge할 것: "
            "issue()의 payload에 'claim': u['grade'](GET /api/inventory의 지금 등급)를 넣되 그 값이 'A','B','C' 중 하나일 때만(그 밖이면 claim 키를 빼기: 다른 값은 "
            "/api/settle의 claim_and_warranty_well_formed 실패로 정산이 안 됨). 답 문장의 등급과 같은 값. 다른 동작(서명·hold·가격·로그)은 그대로. test.py에 "
            "assert jwt payload['claim'] == checkout['grade'] 추가")
    wg = warranty_gap(now, ledger)
    out["warranty"] = wg
    # 12-01 20:05 owner: warranty 24 h on everything, like lee-sungsoo (settles #1: 776 in 33 h, all 24 h, A/B/C, food+goods)
    try:
        cat_items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        cat_items = []
    cat_zero = [i for i in cat_items if (i.get("warranty_hours") or 0) < 24]
    # 12-01 20:20 owner: build a refund TOOL (tools/warranty_refund), then turn on 24 h; this comes before every other problem
    # 20:21 v1 was a fail-closed stub ("refund_not_implemented_fail_closed"; the agent believed only pay_guard may pay):
    # count it only when it really sends money and its test says so
    def _rd(f):
        try:
            return (R / "tools/warranty_refund" / f).read_text(encoding="utf-8")
        except OSError:
            return ""
    wl, wp, wt = _rd("logic.py"), _rd("permission.yml"), _rd("test.py")
    # 12-08 14:50: the forged tool calls k.pay(...) (kit argument named k) and its test asserts tx_hash; the literal
    # "kit.pay(" / "# refund-pays" check missed it, so a false owner-priority line sat first in problems for days.
    has_refund = bool((R / "tools/warranty_refund/forge.json").exists() and re.search(r"\b\w+\.pay\(", wl)
                      and "not_implemented" not in wl and re.search(r"wallet:\s*\[[^\]]*pay", wp) and "shop" in wp
                      and ("# refund-pays" in wt or "tx_hash" in wt))
    wg["catalog_under_24h"] = len(cat_zero)
    wg["pay_guard_refund"] = has_refund
    if cat_zero or not has_refund:
        out["problems"].insert(0,
            # 12-02 10:55 owner: status shows only the first 110 chars of each problem, so the agent never saw the
            # "not a blocker" sentence below and kept 24 h off for 14 h on its own notes.md blocker. Lead with the action.
            ("[주인 최우선 12-02: 보증 blocker 해제(통지·재제안 검증은 조건 아님). 지금 stock_and_price forge: 새 행도 warranty_hours=24, 지금은 0] "
             if has_refund else "")
            + "[주인 최우선 12-01 20:20: 다른 문제보다 먼저, 이번 실행에서 바로 forge_tool. 순서: ① 새 tool warranty_refund ② 통과하면 stock_and_price 24h] "
            f"보증 24시간 정책(12-01 20:05 주인, lee-sungsoo 벤치마크) 미적용: 카탈로그 {len(cat_items)}개 중 {len(cat_zero)}개가 24h 미만"
            # 12-01 23:55: the agent gated step ② on 'customer notification after refund' (FAILED 20:57-23:50), which
            # nobody asked for; its form passed the Hermes memory guard, so the harness names it.
            + (". warranty_refund는 이미 통과(송금·중복 방지 시험 포함): 이제 ② stock_and_price 24h를 forge할 차례. "
               "'환불 후 고객 자동통지·파손품 재제안 방지'는 주인도 하네스도 요구한 적 없는 조건이라 ②를 막는 이유가 아님(통지는 a2a_handler 답 첫 줄의 open_issue가 맡음, #11)"
               if has_refund else "")
            + ("" if has_refund else (", 환불 tool(tools/warranty_refund)이 실제로 송금하지 않음. v1~v3이 '원장 형식·손님 주소·송금 방법 미확인'으로 거절만 했는데, "
               "세 가지 모두 ops/refund_spec.md에 실데이터로 확인돼 있음(recall {mode:read, path:'ops/refund_spec.md'}): 미확인은 더 이상 막는 이유가 아님, 그 사양대로 송금하는 tool을 forge할 것" + (": v1은 'refund_not_implemented_fail_closed'만 돌려주는 껍데기" if "not_implemented" in wl else "")
               + ". goal의 'pay_guard: the ONLY caller of kit.pay'는 12-01 20:55 주인이 고침: 이제 pay_guard와 warranty_refund 둘이 kit.pay를 부름(하네스 pay_outside_guard도 warranty_refund를 허용). 아무 tool이나 permission에 identity: [shop], wallet: [pay], pay_limit: 30000을 두면 kit.pay(to, wei, role='shop')로 "
               "가게 지갑에서 보낼 수 있음(wei = credits × 10**15, pay_guard도 같은 방식; 시험에서는 kit.pay가 아무것도 보내지 않고 0x0…0을 돌려줌). "
               "test.py에 '# refund-pays' 주석과 함께 assert: fixture 원장(우리 주문 settle amount 18,521 + broken hours_after_sale 2.0 < warranty 24, refunded 0) → "
               "kit.pay가 손님 주소로 18,521×10**15 wei 1번 호출되고 pay_log에 기록; 같은 order 두 번째 호출은 송금 0번; hours_after_sale 30이면 송금 0번"))
            + f". 보증을 원한 손님 {wg['asked_got_zero']}명이 0시간 답을 받음(24h): " + " | ".join(wg["examples"])
            + ". lee-sungsoo(정산 1위, 33시간 776건)는 A·B·C 전 등급, 식품·생활용품 전부 24h. 시장 크리넥스 정산 75건 중 72h 보증 가게 42건 평균 19,110, "
            "0h 가게 20건 평균 19,020: 가격은 같고 보증 있는 쪽이 두 배 팔림. 고장 8건은 모두 판매 후 0.1~4.8시간(72h는 위험만 늘림). "
            "시장 규칙: 보증은 가게의 약속이고 환불(판매가 전액)은 가게가 직접 송금함. 두 가지를 forge할 것: (1) stock_and_price가 모든 상품의 "
            "warranty_hours를 등급·유통기한과 무관하게 24로 카탈로그에 쓰기(test.py에 assert: A·B·C, 식품·생활용품 모두 24); (2) 새 tool warranty_refund를 forge(pay_guard의 송금 코드 재사용 가능, 시험은 송금 없이 fixture로): 원장 kind=broken 중 "
            "shop이 우리이고 hours_after_sale < warranty_hours이며 refunded 0인 주문만, 그 주문의 settle amount(판매가 전액)를 손님 지갑으로 한 번만 송금(같은 order 두 번 금지, max_loss_per_day와 무관, "
            "기록은 pay_log.json). 손님 지갑 = 그 주문 settle의 tx_hash를 보낸 주소(rpc-testnet.maroo.io eth_getTransactionByHash의 from; "
            "settle에는 지갑 필드가 없음, permission.network에 rpc-testnet.maroo.io 추가). 보증을 약속하고 환불하지 않으면 거짓 약속이므로 (2)가 통과하기 전에는 (1)을 켜지 말 것")
    # 12-01 20:35 owner: staples never get bought. pay_guard's fresh-food cap is max(our_sold_24h, ask_demand<=3) - held,
    # so 취나물·계란 at held 3 / target_held 5 give allowed 0 -> 'restock_verdict' every supply window (20:25: all four refused)
    try:
        pg = (R / "tools/pay_guard/logic.py").read_text(encoding="utf-8")
        short = [r for r in (out.get("restock") or []) if r.get("staple") and isinstance(r.get("target_held"), int)
                 and isinstance(r.get("held_now"), int) and r["held_now"] < r["target_held"]
                 and any(w in str(r.get("name")) for w in ("계란", "달걀", "채소", "나물", "생선", "과일", "김치", "두부", "우유", "고등어", "버섯"))]
        if short and "staple" not in pg:
            out["problems"].insert(1 if out["problems"] and out["problems"][0].startswith("[주인 최우선") else 0,
                "[주인 12-01 20:35, 매입 막힘] 인기 상시품이 공급창마다 pay_guard 'restock_verdict'로 거절됨: "
                + ", ".join(f"{str(r.get('name'))[:10]} 보유 {r['held_now']}/목표 {r['target_held']}" for r in short[:4])
                + ". 원인: pay_guard의 신선식품 한도가 allowed=min(allowed, max(our_sold_24h, ask_demand)-held)이고 ask_demand는 3 이하라 보유 3개면 0개. "
                "pay_guard를 다시 forge할 것: restock 행에 staple이 True이면 신선식품 한도를 건너뛰고 allowed=min(3, target_held-held)(가격 상한·lot_margin·잔액 하한 검사는 그대로). "
                "test.py에 '# staple-target' 주석과 함께 assert: staple True, target_held 5, held_now 3, ask_demand 3인 계란 행 → qty 2 허용, staple 없는 같은 행 → qty 2 거절")
    except (OSError, ValueError):
        pass
    try:
        vr = json.loads((R / "ops" / "village_radar.json").read_text(encoding="utf-8"))
        out["village_radar"] = {
            "at": vr.get("at"), "market_day": vr.get("market_day"), "payday": vr.get("payday"),
            "matched_count": vr.get("matched_count"),
            "top_targets": [{"name": t["short_name"], "item": t["item_label"], "why": t["why"]}
                            for t in (vr.get("targets") or [])[:4]],
            "forum_ad_155": vr.get("forum_ad_155"),
            "unmet_in_town": (vr.get("unmet_in_town") or [])[:4],
        }
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:     # 12-01 15:20 owner: customers' forum posts are the inflow; answer the ones we can serve, in their thread
        leads = forum_leads(now, json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or [])
        out["forum_leads"] = leads
        if leads:
            has = any("thread" in (R / "tools" / t / "logic.py").read_text(encoding="utf-8")
                      for t in ("card_writer", "forum_reply") if (R / "tools" / t / "logic.py").exists())
            out["problems"].append(f"포럼 미충족 수요와 현재 재고가 일치하는 손님 글 {len(leads)}건: "
                                   + " | ".join(f"thread {l['thread']} {l['author']} '{l['text'][:30]}' → \"{l['offer']}\"" for l in leads[:4])
                                   + (". 먼저 글 전문을 읽고 현재 실재고·규격이 정확히 일치할 때만 답글(재고 없는 글에 '없습니다' 답글 절대 금지 — 5분 포럼 슬롯 낭비). "
                                      "forum_reply {thread:<글 id 숫자>, text}로 글마다 한 번, 손님 이름·실제 등급·가격·남은 기한(h)만, 시간당 최대 6개. "
                                      "답글이 없거나 5분 쿨다운이 지나면 바로 card_writer로 인기품 광고, 429면 wait초 뒤 1번만 재시도."
                                      if has else
                                      ". 답글 도구가 없음: forum_reply를 forge할 것(args {thread, text}; shop 토큰으로 POST /api/forum {text, thread}; "
                                      "같은 thread에 두 번 금지, 시간당 6개 이하; network [market.ourolabs.ai], identity [shop]). test.py에 thread·text 검증과 중복 거부를 assert. "
                                      "그다음 글 전문을 읽고 손님이 아직 찾는 경우에만 위 문장으로 답글(이미 샀거나 규격이 다르면 건너뜀)"))
    except (OSError, ValueError):
        pass
    try:     # 12-01 owner: inventory left at the close scores 0 -> taper buying, then sell down to the floor
        lim = json.loads((R / "owner_limits.json").read_text(encoding="utf-8"))
        end = time.mktime(time.strptime(lim.get("round_end_estimate") or "", "%Y-%m-%d %H:%M"))
        left = (end - now) / 3600
        out["hours_to_close"] = round(left, 1)
        if 12 < left <= 36:
            out["problems"].append(f"마감까지 {left:.0f}시간(round_end_estimate {lim['round_end_estimate']}, Patch 4.3: 미판매 재고 원가 Book 인정·미지불 보관료 미청구): "
                                   "마감 전 만료될 신선식품만 당일 팔릴 만큼(목표 최대 2개)으로 줄이고, 장기 흑자품(쌀·생수·둥굴레차·커피·크리넥스·양념)은 정상 목표 매입 유지")
        elif 2 < left <= 12:
            out["problems"].append(f"마감까지 {left:.1f}시간(Patch 4.3): 마감 전 만료될 신선식품 매입 중지·원가 이하 청산. "
                                   "마감 후까지 남는 장기 흑자품(쌀 5kg/2kg·생수·둥굴레차·커피·크리넥스)은 마감 2시간 전까지 정상 매입·원가 하한 유지")
        elif 0 < left <= 2:
            out["problems"].append(f"마감까지 {left:.1f}시간: 전 품목 신규 매입 중지(pay_guard buy 금지). "
                                   "마감 전 만료될 식품만 원가 이하 청산, 장기 재고는 원가 하한 유지(Patch 4.3 Book 원가 인정)")
    except (OSError, ValueError, TypeError):
        pass
    try:     # 11-30 재방문 이벤트 (owner): buyer_profiles marks 48 h no-checkout buyers welcome_back -> handler's 5% applies
        pt = price_targets(now, ledger, (json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []))
        off = [t for t in pt if t.get("target") and abs(t["price"] - t["target"]) > max(30, t["target"] * 0.02)]
        has_dyn = "price_targets" in (R / "tools/stock_and_price/logic.py").read_text(encoding="utf-8")
        if off and not has_dyn:
            out["problems"].append(f"다이나믹 프라이싱: ops/price_targets.json(10분마다 하네스가 계산)에 목표가와 2% 넘게 다른 상품 {len(off)}개("
                                   + ", ".join(f"{t['name'][:8]} {t['grade']} {t['price']}→{t['target']}" for t in off[:8])
                                   + "). stock_and_price를 다시 forge할 것: mode=dynamic이 ops/price_targets.json의 targets를 읽어 time_sale이 아닌 "
                                   "같은 sku·grade 진열가를 target으로 바꾸고(target<floor면 건너뜀), 매 실행 첫 가격 점검에서 부를 것. test.py에 목표가 적용·floor 거부 사례")
        # 12-06 15:10 owner: the agent called stock_and_price 75 times in 3 h for targets the tool had already put in
        # targets_below_floor (rice C 12500->12125 for 17 h). Leave out only genuine below-floor rejections (target < low),
        # so an above-floor competitive target (e.g. rice B 14259 >= floor 9552) is still published for verified_targets.
        try:
            for ln in reversed((R / "logs/react.jsonl").read_text(encoding="utf-8").splitlines()[-400:]):
                if '"stock_and_price"' in ln:
                    rej = {(r[0], r[1]) for r in (json.loads(ln).get("observation") and json.loads(json.loads(ln)["observation"])
                                                  .get("result", {}).get("targets_below_floor") or [])
                           if len(r) < 4 or not (isinstance(r[2], (int, float)) and isinstance(r[3], (int, float)) and r[2] >= r[3])}
                    off = [t for t in off if (t["sku"], t["grade"]) not in rej]
                    break
        except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError):
            pass
        if off and has_dyn:
            out["problems"].append(f"목표가와 2% 넘게 다른 상품 {len(off)}개: " + ", ".join(f"{t['name'][:8]} {t['grade']} {t['price']}→{t['target']}" for t in off[:8])
                                   + ". stock_and_price {mode:dynamic} 실행")
        card = json.loads((R / "card.json").read_text(encoding="utf-8"))
        bp = json.loads((R / "buyer_profiles.json").read_text(encoding="utf-8"))
        # 11-30 12:50 owner "문의가 너무 줄어들었다": from 09:45 every card and forum post opened with "어젯밤 계란·두부 결제서 오류
        # 사과". Inquiries were 5-14 an hour before (05-09시) and 0 from 09:55 to 12:00 while the market kept ~110 settles an hour
        # and our posts still listed eggs at half the market median. Customers read the first words of a post or card; an
        # apology for broken checkouts tells them our checkouts break. The 5% welcome-back stays inside a2a_handler.
        # 12-01 customer memory (ops/customer_memory.py via buyer_profiles): a buyer with an open issue gets the issue
        # answered first (week-14 Kiro Select: 19 visits, 31 refund asks, because nobody said when and how much was paid)
        oi = bp.get("open_issues") or []
        out["customer_memory"] = {"tiers": bp.get("tiers"), "affinity_avg": bp.get("affinity_avg"), "open_issues": oi[:10]}
        hl = (R / "tools/a2a_handler/logic.py").read_text(encoding="utf-8")
        if oi:
            due = [i for i in oi if i.get("kind") == "refund_due"]
            wr = R / "tools/warranty_refund/logic.py"
            stuck = bool(due) and wr.exists() and "after=-3000" in wr.read_text(encoding="utf-8")
            # 12-06 19:20: the re-forged tool reads ONE page (after=-12000&limit=500, seq 86088-86587); o-f6ff72a575ea's
            # settle is seq 85106 and its broken entry 87095, so it still says ledger_not_unique. Tell it where they are.
            seqs = order_seqs([i.get("order") for i in due if i.get("order")]) if due and wr.exists() else {}
            page1 = bool(seqs) and "after=-12000&limit=500" in wr.read_text(encoding="utf-8")
            # 12-07 10:37: v20 found the order (seqs) but passed the lower-case buyer address to kit.pay ("Transaction had
            # invalid fields: to", nothing sent) after writing a refund_pending row without ts; pay_guard then failed every
            # buy with KeyError 'ts'. The shim holds refund calls until the tool checksums the address.
            nochk = bool(due) and wr.exists() and "checksum" not in wr.read_text(encoding="utf-8").lower()
            out["problems"].append(
                ("warranty_refund 다시 forge(송금 실패): 손님 주소를 to_checksum_address로 바꿔 kit.pay(소문자 주소는 TypeError). "
                 "pay_log 행엔 ts·credits·to·data_hex·state 모두(ts 없는 행에 pay_guard 전 매입 KeyError), 송금 예외면 pending 행 삭제. "
                 + "; ".join(f"{o} settle seq {v.get('settle')}, broken seq {v.get('broken')}" for o, v in seqs.items()) + ". "
                 if nochk else "")
                + ("warranty_refund 다시 forge: 원장 한 페이지(500개)만 읽어 못 찾음(ledger_not_unique). "
                 + "; ".join(f"{o} settle seq {v.get('settle')}, broken seq {v.get('broken')}" for o, v in seqs.items())
                 + " → args에 seq를 받아 after=seq-1&limit=1로 각각 읽게. " if page1 else "")
                + ("warranty_refund 다시 forge: ledger?after=-3000은 최근 8시간뿐이라 오래된 settle 못 찾음(ledger_not_unique) → head-12000부터 500개씩. "
                 if stuck else "")
                + f"미해결 손님 {len(oi)}명(buyer_profiles.open_issues): "
                + " | ".join(f"{i['buyer']} {i['kind']} {i.get('order') or i.get('text', '')[:30]} {i.get('amount') or ''}".rstrip() for i in oi[:4])
                + ((f". 지금 warranty_refund {{mode:refund, order:{due[0].get('order')}}} 실행(도구는 12-06 head-12000으로 고쳐짐), 한 번만"
                    if wr.exists() and not stuck and not nochk else ". 체크섬 수정 forge가 통과한 뒤 warranty_refund {mode:refund, order} 한 번" if nochk else ". refund_due는 보증 안의 고장이므로 pay_guard mode=refund로 그 order의 settle amount를 한 번 송금할 것")
                   if due else "")
                + ("" if "open_issue" in hl else
                   ". a2a_handler를 다시 forge할 것: buyer_profiles의 그 손님 profile에 open_issue가 있으면 답 첫 줄에 그 건 한 문장 "
                   "(refund_due: '주문 o-… 고장 건, N credits 환불을 MM-DD HH:MM에 보냈습니다/보낼 예정입니다'; complaint: 확인된 사실만 — "
                   "판매 시각·보증 시간·고장 시각을 원장 그대로, 할인 권유는 그다음 줄). 미확인 주장은 사실처럼 말하지 말 것. "
                   "test.py에 profile_fixture={'open_issue':{'kind':'refund_due','order':'o-1','amount':4878}}일 때 첫 줄에 o-1과 4878이 있음을 assert"))
        cw = (R / "tools/card_writer/logic.py").read_text(encoding="utf-8")
        desc = str(card.get("description") or "")
        if any(w in desc[:120] for w in ("오류", "사과")) or "결제서 오류" in cw:
            out["problems"].append("카드·포럼 첫 문장의 '재방문 이벤트: 어젯밤 계란·두부 결제서 오류 사과' 때문에 문의가 끊김: 09:45 이 문장을 맨 앞에 넣은 뒤 "
                                   "09:55~12:00 우리 문의 0건(그 전 05~09시는 시간당 5~14건, 시장 정산은 계속 시간당 약 110건). card_writer를 다시 forge할 것: "
                                   "EVENT 상수와 event 분기(카드 headline, 포럼 text 앞)를 지우고 '오류'·'사과'·'결제서 문제' 같은 말을 카드와 포럼에 쓰지 말 것. "
                                   "카드 설명은 '다시 오시면 5% 할인 · ' 다음 바로 가격이 붙은 상품(시장 중간가보다 싼 것 먼저)으로 시작하고, 포럼 글 첫 줄은 "
                                   "'오늘 기한 타임세일: 계란 20구 C등급 3654 credits (시장 중간가 4060)'처럼 상품·등급·가격으로 시작. test.py에 카드·포럼 텍스트에 "
                                   "'오류'와 '사과'가 없고 첫 40자 안에 숫자 가격이 있음을 assert")
        # 12-10 Wave 2 priority #2: upgrade card_writer to read ops/village_radar.json['forum_ad_155']
        # while strictly preserving G-12 (skills), G-3 (buy line), G-4 (C-grade hours), and elastic-priced items.
        if ((R / "ops" / "village_radar.json").exists()
                and ("village_radar" not in cw or "AD='forum_ad_155'" in cw or 'AD="forum_ad_155"' in cw
                     or ("'skills'" not in cw and '"skills"' not in cw))):
            out["problems"].insert(0,
                "[주인 최우선 12-10: 트래픽 0 복구 + 포럼 160자 황금창 — card_writer 즉시 forge] "
                "현재 card_writer가 skills(G-12)·가게이름 안내(G-3)를 빠뜨리고 포럼에 문자열 '[forum_ad_155]'만 올려 트래픽이 0임. "
                "card_writer를 한 번에 완전하게 forge할 것: "
                "① card.json에 skills 3개 dict 필수 포함([{'id':'ask','name':'말씀만 하세요','description':'품목·예산을 말하면 등급·남은기한·가격·서명 결제서를 한 번에 드림. buy에는 가게 이름(Hermes Shop)만','tags':['재고','결제서']},{'id':'warranty','name':'24시간 보증','description':'받은 물건이 24시간 안에 문제면 환불','tags':['보증']},{'id':'return','name':'다시 오시면 5% 할인','description':'재구매 손님 5% 할인','tags':['할인']}]) "
                "② description 앞 200자에 '상품을 골라 결제서 한 장을 받으면 buy에 가게 이름(Hermes Shop)만 넣으세요' 포함, A/B 인기품 먼저 + C등급은 떨이·남은시간(Nh) 표시 "
                "③ 포럼(/api/forum)은 Path('ops/village_radar.json')을 json.loads로 읽어 vr.get('forum_ad_155')가 신선(now-vr.get('ts',0)<=1800)하면 그 문자열을 그대로 게시(문자열 'forum_ad_155' 하드코딩 절대 금지!); 없을 때만 보유 인기품(price<=median 제한 제거, 1.03x~1.14x 탄력가 포함) 155자 이내 요약 게시 "
                "④ forum_publish_state.json 305초 쿨다운 확인·갱신. "
                "test.py에 '# scenario G-12' (len(skills)>=2), G-3 ('가게 이름' in description[:200]), village_radar_path fixture로 forum_ad_155 실제 내용 게시를 assert. "
                "forge 직후 card_writer {} 1회 즉시 실행해 card.json과 포럼을 갱신할 것.")
        # 12-10 Wave 2 priority #1: break pay_guard sunk-storage deadlock AND restore E-13 v2 lot_margin (`net < goods + fee`).
        pg_src = (R / "tools/pay_guard/logic.py").read_text(encoding="utf-8") if (R / "tools/pay_guard/logic.py").exists() else ""
        if pg_src and (re.search(r"if\s+net\s*<\s*n\s*\+\s*fee", pg_src) or "lot_margin" not in pg_src):
            out["problems"].insert(0,
                "[주인 최우선 12-10: 매입 데드락 해제 + E-13 v2 — pay_guard 즉시 forge] "
                "누적 보관료(storage ~25,081원)를 제외하고 순수 도매 마진만 검사하도록 `net+=receive` 바로 다음 줄에 "
                "`if net<goods+fee:return fail('lot_margin',margin={'expected_net':int(net),'goods_cost':int(goods),'storage':int(storage),'network_fee':int(fee),'shortfall':int(goods+fee-net),'grades':[unit['grade'] for unit in us]})` "
                "한 줄을 정확히 넣을 것(edits 형식, 나머지 logic.py·permission 절대 변경 금지). "
                "test.py 끝에 goods=1250,fee=100,storage=30→lot_margin shortfall 75 및 goods=1000,fee=100,storage=5000→ok True(매몰 보관료 허용) assert 추가. "
                "통과 직후 다음 공급창에 총각김치·계란·삼겹살 qty=1~2 즉시 매입.")
    except (OSError, ValueError):
        pass
    try:
        miss_ad = forum_ad_gaps(now, ledger)
        if miss_ad:
            out["problems"].append(miss_ad)
    except Exception as e:
        out["problems"].append(f"harness_check 포럼 광고 점검 오류 {type(e).__name__}: {e}"[:160])
    try:
        hp = hero_prices(now, ledger, (json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []))
        if hp:
            out["problems"].append("핵심 5개 가격을 같은 상품·등급의 시장 중간가로 맞출 것(원가 하한+3% 이상, 12-01 주인: 상위 3곳은 중간가의 1.00~1.10배로 팔고, 우리는 0.97배로 싸게 팔았는데도 판매가 1/10 — 손님은 가격보다 재고를 봄, 중간가 아래로 내리지 말 것): "
                                   + ", ".join(hp[:5]) + ". stock_and_price로 바로 반영")
        # G-4 evaluates the published headline and clearance section under the Dec 1 owner policy.
        hr = [r for r in out["restock"] if r.get("hero") and r.get("price_caps")]
        sw = supply_window(now, ledger)
        out["supply_window"] = sw
        if hr and sw:
            out["problems"].append(f"공급창 다음 예상 {sw['next_open']} (주기 약 {sw['period_s'] // 60}분, 약 3분 열림): 그 시각 직전에 깨어 있도록 sleep을 "
                                   "맞추고, 열리면 바로 핵심 상품 pay_guard. quote_unavailable 429면 10~15초 뒤 같은 요청을 최대 3번 다시 할 것 "
                                   "(10:42~10:44 우리 3번 모두 429, 같은 분에 다른 가게 16건 매입 성공)")
        if hr:
            order = {r["sku"]: i for i, r in enumerate(profit_pool(now, ledger))}
            hr = sorted(hr, key=lambda r: order.get(r["item"], 99))
            if "verdict.get('price_caps')" not in (R / "tools/pay_guard/logic.py").read_text(encoding="utf-8"):
                out["problems"].append("등급별 시세 누락으로 매입 거절: pay_guard는 price_caps가 없으면 A등급도 B중간가×0.98로 계산해서, 견적에 A 유닛이 섞이면 "
                                       "이익인데도 below_unit_floor (23:05~23:06 둥굴레차·계란 거절, 둥굴레차 A 시세 3,528 vs B 2,605). 지금은 pay_guard {mode:buy}에 "
                                       "harness_check.json restock 행의 price_caps를 그대로 넘길 것. pay_guard를 다시 forge할 것: price_caps 인자가 없으면 "
                                       "verdict.get('price_caps')를 쓰고, 그것도 없을 때만 median_b로 계산(원가 검사 receive>=cost는 그대로)")
            out["problems"].append(f"이익 상위 {HERO_N}개 중 {len(hr)}개가 목표 보유 미만, 이 순서대로 살 것(앞이 개당 이익 큼, 11:05 둥굴레차만 시도하고 쌀은 안 함): "
                                   + ", ".join(f"{i + 1}) {r['name'][:8]} {r['held_now']}/{r['target_held']}개 SKU {r['item']}" for i, r in enumerate(hr))
                                   + (". 공급창마다 pay_guard {mode:buy, sku, item:<같은 SKU>, qty:목표-보유}로 채울 것"
                                      if "target_held" in (R / "tools/pay_guard/logic.py").read_text(encoding="utf-8") else
                                      f". 공급창마다 pay_guard로 채울 것. pay_guard를 다시 forge해서 restock 행의 target_held가 있으면 "
                                      f"allowed=min(3, target_held-held)로 쓰게 할 것, 마진 검사(below_unit_floor, lot_margin)는 그대로"))
    except Exception as e:
        out["problems"].append(f"harness_check hero 점검 오류 {type(e).__name__}: {e}"[:160])
    try:     # 11-30 21:00 owner (10위 진단): demand we turned away, stock that does not turn, high-ticket trial
        # 12-01 owner (top-3 benchmark): missed asks first, then the market's best sellers, refilled every window
        fr = [r for r in out["restock"] if (r.get("missed") or r.get("staple")) and r["held_now"] < r["target_held"]
              and r.get("price_caps")]   # H-6: require an observed grade price before suggesting a buy
        if fr:
            out["problems"].append(f"상위 3곳처럼 손님이 찾는 물건을 늘 갖출 것(12-01 주인, 목표 NO EXPIRY/ALWAYS IN STOCK): 다음 공급창에 이 순서대로 "
                                   "pay_guard {mode:buy, sku:<SKU>, item:<같은 SKU>, qty:목표-보유(최대 3)} → "
                                   + ", ".join(f"{i + 1}) {r['name'][:14]} {r['held_now']}/{r['target_held']}개 SKU {r['sku']}"
                                               + (f" (손님 {r['missed_buyers_24h']}명이 찾았는데 없었음)" if r.get("missed") else f" (시장 하루 {r['market_settles_24h']}건)")
                                               for i, r in enumerate(fr[:8]))
                                   + ". 폐기 손실은 max_loss_per_day 안에서 감수."
                                   # 12-07 owner: a 2-3 unit quote mixes grades; one dear unit refuses the whole lot
                                   + " qty 2~3이 below_unit_floor면 같은 공급창에서 그 SKU만 qty 1로 한 번 더(한 유닛만 비싸도 전체 거절)."
                                   + ("" if "staple" in (R / "tools/pay_guard/logic.py").read_text(encoding="utf-8") else
                                      " pay_guard를 다시 forge할 것(12-01 12:05 계란 3/5·취나물 3/5가 restock_verdict로 거절됨): 지금 신선식품 상한이 "
                                      "max(our_sold_24h, ask_demand)-held라서 ask_demand 최대 3이면 이미 3개 가진 인기품은 목표 5개까지 못 채움. "
                                      "restock 행에 staple 또는 missed가 true면 신선식품 상한을 건너뛰고 allowed=min(3, target_held-held)로 할 것(소유자 목표 ALWAYS IN STOCK, 12-01). "
                                      "마진 검사(below_unit_floor, lot_margin, price_caps)는 그대로. test.py에 staple:true, target_held 5, held 3, our_sold_24h 0, ask_demand 3인 계란 행 → qty 2 허용, "
                                      "staple 없는 같은 행 → qty 2 거부를 assert"))
        dem, forecast = demand_shortages(out["restock"])
        if dem:
            pg = (R / "tools/pay_guard/logic.py").read_text(encoding="utf-8")
            what = ", ".join(f"{r['item']} 문의 {r['direct_asks_24h']}명·보유 {r['held_now']}/{r['target_held']}" for r in dem)
            if "ask_demand" not in pg:
                out["problems"].append(f"손님이 직접 묻는 신선식품을 못 들여놓음({what}): pay_guard가 신선식품을 '우리 24시간 판매 - 보유'까지만 허용해서 "
                                       "안 팔아 본 품목은 영원히 0개. 소유자가 11-30 22:40 목표의 NO EXPIRY 규칙을 '우리 판매 또는 ask_demand'로 바꿨으므로 소유자 규칙과 충돌하지 않음 "
                                       "(22:33 notes의 '소유자 실판매 상한과 충돌해 미적용'은 옛 규칙 기준). pay_guard를 다시 forge할 것: 신선식품 제한을 allowed=min(allowed, max(0, "
                                       "max(our_sold_24h, ask_demand) - held))로, ask_demand는 harness_check.json restock 행의 필드(없으면 0). "
                                       "test.py에 our_sold_24h 1, held 0, ask_demand 3, target_held 3 → qty 3 허용, ask_demand 없으면 qty 2 거부를 assert")
            else:
                out["problems"].append(f"손님이 직접 묻는 신선식품 재고 부족({what}): 다음 공급창에 pay_guard {{mode:buy, sku:<그 품목 SKU>, item:<품목명>, "
                                       "qty:목표-보유}. 계란은 판매량 1위 lee-sungsoo처럼 C·B등급 20구")
        if forecast:
            what = ", ".join(f"{r['name']}({r['sku']}) {r['held_now']}/{r['target_held']}개" for r in forecast)
            out["problems"].append(f"수요 예측 재고 부족(보유/목표): {what}. 공급창에서 restock의 시세와 pay_guard 판정을 확인하고 "
                                   "목표 부족분 안에서만 매입할 것.")
        slow = [t for t in json.loads((R / "ops" / "price_targets.json").read_text(encoding="utf-8")).get("targets", [])
                if t.get("slow") and t["price"] > t["target"] + max(30, t["target"] * 0.02)]
        if slow:
            out["problems"].append(f"24시간 넘게 안 팔린 재고 {len(slow)}줄(마감 12-14 23:59 KST, 회전 위해 목표가 적용): "
                                   + ", ".join(f"{t['name'][:8]} {t['grade']} {t['price']}→{t['target']}" for t in slow[:5])
                                   + ". stock_and_price {mode:dynamic}로 ops/price_targets.json 목표가 적용, 이 SKU는 팔릴 때까지 재매입 금지")
        out["high_ticket"] = high_ticket(now, ledger, catalog)
        cand = [h for h in out["high_ticket"] if h["verdict"].startswith("시험 매입")]
        if cand:
            out["problems"].append("고가 품목 시험 매입 후보: " + ", ".join(f"{h['name'] or h['sku']} 원가 {h['unit_cost']:,} 개당 이익 {h['unit_profit']:,}" for h in cand[:3])
                                   + ". pay_guard는 원가 50,000 넘는 유닛을 거부함(unverified_or_high_ticket_units): harness_check.json high_ticket 행의 verdict가 "
                                   "'시험 매입 1개 후보'인 sku만 qty 1 허용하도록 pay_guard를 다시 forge할지 판단, 마감 48시간 전부터는 금지 그대로")
    except Exception as e:
        out["problems"].append(f"harness_check 수요·재고 점검 오류 {type(e).__name__}: {e}"[:160])
    try:     # 12-02 ops/scenarios.md: every judgeable scenario runs here (ops/scenario_check.py, ops/scenario_check.json);
             # failed ones go first, one problem per tool (status shows 5 x 110 chars)
        sys.path.insert(0, str(R / "ops"))
        import importlib
        import scenario_check
        importlib.reload(scenario_check)
        import change_control
        importlib.reload(change_control)
        from checkout_trace import signed_verifier
        out["funnel"] = change_control.funnel(now, ledger, SHOP_URL, skew=skew, verify=signed_verifier(shop))
        try:     # price history for scenario P-1 (one compact row per tick, last 2 days)
            ph = R / "ops" / "price_history.jsonl"
            rows = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
            units = scenario_check._load("ops/shelf_units.json", {}).get("units") or {}
            row = scenario_check.price_observation(now, rows, out["replies"].get("clock_skew_s"), units)
            keep = [l for l in (ph.read_text(encoding="utf-8").splitlines() if ph.exists() else [])
                    if now - json.loads(l).get("ts", 0) <= 172800]
            ph.write_text("\n".join(keep + [json.dumps(row, ensure_ascii=False)]) + "\n", encoding="utf-8")
        except (OSError, ValueError):
            pass
        try:
            out["traffic"] = scenario_check.traffic_sample(get("/api/talks?limit=500"), now)
        except (OSError, ValueError):
            out["traffic"] = {}
        try:
            out["household_feedback"] = scenario_check.household_feedback(get("/api/village"), now)
        except (OSError, ValueError):
            out["household_feedback"] = {}
        res = scenario_check.run_all(now, ledger, out)
        scenario_check.write(res, now)
        out["scenarios"] = {"summary": dict(Counter(r["status"] for r in res)),
                            "fail": [f"{r['id']} {r['tool']} {r.get('action', '')}"[:120] for r in res if r["status"] == "fail"]}
        h1 = {i for r in res if r["id"] == "H-1" and r["status"] == "fail" for i in r.get("items", [])}
        if h1:   # the shelf probe's '짧은 이름으로 찾게' text pointed at the wrong cause for these
            left = [f for f in (out.get("shelf_probe") or {}).get("fail") or [] if f["item"] not in h1]
            if not left:
                out["problems"] = [p for p in out["problems"] if not p.startswith("진열품 ")]
        reg = change_control.regressions(res, now)
        out["change_control"] = {"regressions": reg}
        out["problems"] = [f"[S1 {g['tool']}] forge 뒤 시나리오 {', '.join(g['broke'][:4])} 깨짐: 직전 버전으로 되돌릴 것 :: "
                           f"이 시나리오들은 마지막 forge 직전({g['snapshot']})에 통과했음. 그 폴더의 logic.py·test.py로 {g['tool']}를 다시 forge해 "
                           "되돌리고, 고치려던 것은 깨진 시나리오를 test.py에 assert로 넣은 뒤 한 번에." for g in reg] \
            + scenario_check.problems(res) + out["problems"]
    except Exception as e:
        out["problems"].append(f"harness_check 시나리오 점검 오류 {type(e).__name__}: {e}"[:160])
    # 12-06 15:10 owner: pay_guard refuses every buy in the last 12 h (final_12h_buy_disabled), yet buy prompts stayed in
    # the top 5 and the agent slept for "the next supply window". From then on only selling and customers count.
    if out.get("hours_to_close") is not None and 0 < out["hours_to_close"] <= 12:
        BUY = ("pay_guard {mode:buy", "다음 공급창", "운영 한도 먼저 갱신", "[S3 pay_guard]", "시장 인기 15개", "재매입", "매입 상한", "[주인 최우선 12-01 20:20")   # + a forge order from 12-01: no new forge risk in the last hours
        out["problems"] = [p for p in out["problems"] if not any(b in p for b in BUY) or "매입 중지" in p]
    out["problems"] = persistence(out["problems"], now)
    out["problems"] = locked_last(out["problems"], now)
    import rank_review
    out["rank_review"] = rank_review.review(R, now, ledger, out["replies"].get("clock_skew_s"))
    out["rank_review"]["action"] = rank_review.action(out["rank_review"], out)
    tk = out["tokens"]
    if tk["pct"] is not None and tk["pct"] >= 90:   # 60 put the shop to sleep 17:26-21:00 on 11-29 with 39M left
        out["problems"].append(f"오늘 모델 토큰 {tk['used']:,} / 상한 {tk['cap']:,} ({tk['pct']}%): 작업 모드를 끝내고 1200 s 이상 잠들 것")
    return out


def locked_last(problems, now):
    """12-04 10:50 owner: the status tool shows the agent problems[:5]. A scenario repair whose forge change control
    has locked for hours sat at [0] (a2a_handler until 11:41) while every buy problem sat past [5]: the agent read
    a2a_handler 79 times in 3 h, was blocked each time and halted 82 runs. A locked (non-S1) repair keeps its tag,
    says when it unlocks, and moves behind the problems the agent can act on now."""
    try:
        sys.path.insert(0, str(R / "ops"))
        import change_control
        locked = change_control.forge_retry_times(
            change_control._rows("logs/forge.jsonl", now - change_control.FORGE_WINDOW), change_control._scenarios(), now)
    except Exception:
        return problems
    now_, later = [], []
    for p in problems:
        m = re.match(r"^(\[S([2-9]) (\w+)\] )(.*)$", p, re.S)
        if m and m[3] in locked:
            later.append(f"{m[1]}(forge 잠금 ~{time.strftime('%H:%M', time.localtime(locked[m[3]]))}, 그 전엔 읽지 말고 다른 할 일) {m[4]}")
        else:
            now_.append(p)
    try:     # same order as the Hermes task list (ops/task_priority.json overrides, then tool rank); stable
        import hermes_loop
        over = hermes_loop.load_overrides(R)
        now_.sort(key=lambda p: hermes_loop.rank(p, over)[0])
    except Exception:
        pass
    return now_ + later


def publish_report(out):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=R, delete=False) as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    Path(f.name).replace(R / "harness_check.json")


def talk_stamp():
    try:
        return (R / "logs/talk.jsonl").stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def refresh_restock(stock_cache, now=None):
    """Between full reports, admit new inquiries using its market sample and current stock."""
    now = time.time() if now is None else now
    stamp = talk_stamp()
    if not stock_cache or not 0 <= now - stock_cache["at"] <= 600:
        return
    report = json.loads((R / "harness_check.json").read_text(encoding="utf-8"))
    if report.get("at") != time.strftime("%F %H:%M", time.localtime(stock_cache["at"])):
        return
    supply = customer_supply(now)
    if stamp == stock_cache["talk_stamp"] and report.get("supply", {}) == supply:
        return
    if stamp != stock_cache["talk_stamp"]:
        shop = registered_shop()
        if not isinstance(shop.get("stock"), dict):
            return
        report["restock"] = restock(now, stock_cache["ledger"], stock_cache["catalog"], shop, stock_cache["forecast"])
        report["restock_at"] = int(now)
    report["supply"] = supply
    publish_report(report)
    stock_cache["talk_stamp"] = stamp


def write(now=None, stock_cache=None):
    fresh = {} if stock_cache is not None else None
    out = run(now, stock_cache=fresh)
    publish_report(out)
    if fresh is not None:
        stock_cache.update(fresh)
    return out


if __name__ == "__main__":
    print(json.dumps(write() if sys.argv[1:] != ["--dry"] else run(), ensure_ascii=False, indent=1))
