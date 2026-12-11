#!/usr/bin/env python3
"""Real-time in-town customer demand radar from GET /api/village.

Reads the 100 active households currently in town (their live `thinking` and recent
`feeling` / `feeling_about`), matches them against our live catalog (`public/catalog.json`)
and `buyer_profiles.json`, prioritizes competitor-disappointed buyers and our returning
regulars, and pre-builds a <=155-character forum super-ad that fits 100% inside
customer.py's 160-character forum_text() window without truncation.
"""
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

R = Path(__file__).resolve().parent.parent
OUT = R / "ops" / "village_radar.json"
MARKET = "https://market.ourolabs.ai"
SHOP_NAME = "Hermes Shop"
MAX_AD_CHARS = 155

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_demand import word_matches  # noqa: E402

# Priority order synced with harness_check.CORE_HOLD (15 profitable high-velocity SKUs).
PRIORITY_SKUS = (
    "G08f8a849",  # 독도사랑 새청무 쌀 5kg
    "Gab7c8b3d",  # 한계란 난각번호 1번 계란 20구
    "G02f9f99c",  # 한상궁김치 총각김치 2kg
    "G045659e8",  # 손질 가자미 특대 1.4kg
    "G159be1f8",  # [반찬천국] 취나물
    "G82c2dc86",  # Fresh 노르웨이산 자반고등어 1손
    "G3c4127d8",  # 2026년 햅쌀 국산 백미 쌀 2kg
    "G00b8acf0",  # 몽베스트 무라벨 생수 2L×6병
    "G0746760c",  # 동서 둥굴레차 50T 60g
    "G1f5bc355",  # 당일수확 쌈채소 모듬 4종 1kg
    "G00c60e91",  # UCC 하와이 코나 커피 337ml
    "G6e208aec",  # [도드람한돈] 생 삼겹살 500g
    "G5e1cf31d",  # 후디스 그릭요거트 400g×2
    "G65142db1",  # 다담 된장/청국장 양념
    "Ge7c7a1f6",  # 크리넥스 3겹 24롤
)

# (label shown to buyer, thinking regex, catalog word(s) to match via word_matches)
INTENT_RULES = (
    ("쌀", re.compile(r"쌀|햅쌀|백미|잡곡|현미"), ("쌀",)),
    ("김치", re.compile(r"김치|총각김치|알타리"), ("총각김치", "김치")),
    ("계란", re.compile(r"계란|달걀|유정란"), ("계란",)),
    ("삼겹살", re.compile(r"삼겹살|돼지고기|구이용\s*고기|고기"), ("삼겹살", "돼지고기")),
    ("생선", re.compile(r"가자미|고등어|생선|멸치"), ("가자미", "고등어", "멸치")),
    ("나물", re.compile(r"취나물|나물|시금치|부추|쌈채소|채소|야채"), ("취나물", "시금치", "부추", "쌈채소")),
    ("휴지", re.compile(r"크리넥스|화장지|휴지|티슈"), ("크리넥스", "화장지", "휴지")),
    ("요거트", re.compile(r"요거트|요구르트"), ("요거트",)),
    ("된장", re.compile(r"된장|청국장|강된장|찌개\s*양념|양념"), ("된장", "청국장")),
    ("칼국수", re.compile(r"칼국수|국수|면"), ("칼국수",)),
    ("커피", re.compile(r"커피|원두|아메리카노"), ("커피",)),
    ("과자", re.compile(r"과자|크래커|스낵|간식|고구마스틱"), ("과자", "크래커", "고구마스틱")),
    ("두부", re.compile(r"두부|순두부|연두부"), ("두부",)),
    ("우유", re.compile(r"우유"), ("우유",)),
    ("생수", re.compile(r"생수|광천수|먹는\s*샘물|몽베스트"), ("생수",)),
    ("차", re.compile(r"(?<![가-힣])차(?=$|\s|[.,?!]|(?:가|를|는|도|하고|랑|와|나|며)(?![가-힣]))|둥굴레차|보리차|녹차|허브차"), ("둥굴레차", "보리차", "녹차", "허브차")),
)

SHORT_LABELS = (
    ("새청무 쌀 5kg", "새청무쌀5kg"),
    ("백미 쌀 2kg", "쌀2kg"),
    ("계란", "계란20구"),
    ("총각김치", "총각김치2kg"),
    ("가자미", "가자미"),
    ("고등어", "고등어"),
    ("삼겹살", "삼겹살500g"),
    ("크리넥스", "크리넥스24롤"),
    ("그릭요거트", "그릭요거트"),
    ("취나물", "취나물"),
    ("쌈채소", "쌈채소"),
    ("청국장", "다담된장양념"),
    ("옛날과자", "옛날과자"),
    ("칼국수", "칼국수"),
    ("코나 커피", "코나커피"),
    ("지리멸치", "지리멸치"),
    ("고구마스틱", "고구마스틱"),
    ("생수", "생수6병"),
    ("둥굴레차", "둥굴레차"),
    ("키친타올 걸이", "키친타올걸이"),
)

ACCESSORY = re.compile(r"꽂이|거치대|걸이|홀더|케이스|정리대|보관함")


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=15) as r:
        return json.loads(r.read())


def short_label(name):
    s = str(name or "")
    for pat, label in SHORT_LABELS:
        if pat in s:
            return label
    clean = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s).strip()
    return "".join(clean.split()[:2])[:10]


def _sku_rank(sku):
    try:
        return PRIORITY_SKUS.index(sku)
    except ValueError:
        return len(PRIORITY_SKUS)


def _match_catalog(words, items, now):
    hits = []
    for it in items:
        if not isinstance(it, dict) or not it.get("units") or type(it.get("price")) is not int:
            continue
        name = str(it.get("name") or "")
        exp = it.get("expires_at")
        if isinstance(exp, (int, float)) and exp <= now + 3 * 3600:
            continue  # never pitch items expiring within 3h
        if any(word_matches(w, name) and (not ACCESSORY.search(name) or ACCESSORY.search(w)) for w in words):
            hits.append(it)
    if not hits:
        return None
    hits.sort(key=lambda x: (
        _sku_rank(x.get("sku")),
        "BAC".index(x["grade"]) if x.get("grade") in ("A", "B", "C") else 3,
        x["price"],
    ))
    return hits[0]


def _offer_matches_label(item, offer_text, label):
    """Check whether a rendered offer corresponds to a called-out item label."""
    if label in offer_text:
        return True
    name = str(item.get("name") or "")
    for rule_label, _rx, words in INTENT_RULES:
        if rule_label == label:
            return any(word_matches(w, name) or w in offer_text for w in words)
    return False


def _is_c_eligible(item, now):
    if item.get("grade") != "C":
        return True
    exp = item.get("expires_at")
    return not isinstance(exp, (int, float)) or exp >= now + 6 * 3600


def build_forum_ad_155(items, targets, now, *, market_day=False, payday=False, max_chars=MAX_AD_CHARS):
    """Build a dense, zero-truncation <=155-char forum post with callout-offer consistency."""
    tag = "장날" if market_day else ("월급날" if payday else "")
    prefix = f"[Hermes{' ' + tag if tag else ''}]"
    suffix = " | 단골5%·24h보증·5분보류"
    priority_set = set(PRIORITY_SKUS)

    # 1. Rank live stocked items: CORE A/B -> CORE C (>=6h) -> non-core A/B -> other C (>=6h)
    live = []
    for it in items:
        if not isinstance(it, dict) or not it.get("units") or type(it.get("price")) is not int:
            continue
        exp = it.get("expires_at")
        if isinstance(exp, (int, float)) and exp <= now + 3 * 3600:
            continue
        live.append(it)

    def tier(x):
        is_core = x.get("sku") in priority_set
        is_ab = x.get("grade") in ("A", "B")
        if is_core and is_ab:
            return 0
        if is_core and _is_c_eligible(x, now):
            return 1
        if is_ab:
            return 2
        return 3 if _is_c_eligible(x, now) else 4

    live.sort(key=lambda x: (
        tier(x),
        _sku_rank(x.get("sku")),
        "BAC".index(x["grade"]) if x.get("grade") in ("A", "B", "C") else 3,
        x["price"],
    ))
    offer_entries, seen_skus = [], set()
    for it in live:
        sku = it.get("sku")
        if not sku or sku in seen_skus:
            continue
        seen_skus.add(sku)
        exp = it.get("expires_at")
        hrs = f"({max(1, int((float(exp) - now) / 3600))}h)" if isinstance(exp, (int, float)) and exp > now else ""
        offer_entries.append((it, f"{short_label(it.get('name'))} {it.get('grade')}{it['price']}{hrs}"))

    # 2. Collect candidate buyer callout groups whose item is eligible (A/B or C >=6h) and exists in offer_entries
    by_lbl = []
    if targets:
        seen_names = set()
        for t in targets:
            sn = t["short_name"]
            if sn in seen_names or len(seen_names) >= 3:
                continue
            lbl = t["item_label"]
            matched = next(
                (e for e in offer_entries if _is_c_eligible(e[0], now) and _offer_matches_label(e[0], e[1], lbl)),
                None,
            )
            if matched is None:
                continue
            seen_names.add(sn)
            grp = next((g for g in by_lbl if g[0] == lbl), None)
            if grp:
                grp[1].append(sn)
            else:
                by_lbl.append([lbl, [sn]])

    def pack(callout_groups):
        callout = ""
        if callout_groups:
            parts = [f"{'·'.join(ns)}님 {lbl}" for lbl, ns in callout_groups[:2]]
            if parts:
                callout = " " + ",".join(parts) + "!"
        head = prefix + callout
        # Ensure offers for called-out labels are promoted ahead of lower-priority offers
        ordered = list(offer_entries)
        promoted = []
        for lbl, _ in callout_groups[:2]:
            for entry in ordered:
                if entry not in promoted and _is_c_eligible(entry[0], now) and _offer_matches_label(entry[0], entry[1], lbl):
                    promoted.append(entry)
                    break
        pool = promoted + [e for e in ordered if e not in promoted]
        chosen = []
        for entry in pool:
            txt = entry[1]
            body = " " + "·".join([c[1] for c in chosen] + [txt])
            if len(head + body + suffix) <= max_chars:
                chosen.append(entry)
        return head, chosen

    # 3. Iteratively keep only callout groups whose item actually fit into chosen offers
    active_groups = by_lbl[:2]
    while True:
        head, chosen = pack(active_groups)
        if not chosen:
            if active_groups:
                active_groups = active_groups[:-1]
                continue
            return (prefix + suffix)[:max_chars]
        kept = [g for g in active_groups if any(_offer_matches_label(e[0], e[1], g[0]) for e in chosen)]
        if len(kept) == len(active_groups):
            break
        active_groups = kept

    ad = head + " " + "·".join(e[1] for e in chosen) + suffix
    return ad[:max_chars]


def compute(now, village, catalog_items, profiles=None):
    buyers_map = (profiles or {}).get("buyers") if isinstance(profiles, dict) else {}
    if not isinstance(buyers_map, dict):
        buyers_map = {}

    in_town = village.get("in_town") or [] if isinstance(village, dict) else []
    targets = []
    unmet = Counter()

    for h in in_town:
        if not isinstance(h, dict):
            continue
        name = str(h.get("name") or "")
        thinking = str(h.get("thinking") or "")
        if not name or not thinking:
            continue
        feel_good = h.get("feeling_good")
        feel_about = str(h.get("feeling_about") or "")
        feeling = str(h.get("feeling") or "")
        if feel_good is False and feel_about == SHOP_NAME:
            continue  # do not pitch an ad at a buyer currently upset with us

        short_name = name.split("-")[0]
        prof = buyers_map.get(name) or {}
        is_regular = bool(prof.get("bought_before"))
        comp_unhappy = (feel_good is False and bool(feel_about) and feel_about != SHOP_NAME)

        best = None
        for label, rx, cat_words in INTENT_RULES:
            if not rx.search(thinking):
                continue
            item = _match_catalog(cat_words, catalog_items or [], now)
            if item is None:
                unmet[label] += 1
                continue
            sku = item.get("sku")
            sku_bonus = max(0, len(PRIORITY_SKUS) - _sku_rank(sku))
            score = (30 if comp_unhappy else 0) + (20 if is_regular else 0) + 10 + sku_bonus
            reasons = []
            if comp_unhappy:
                reasons.append(f"타점불만({feel_about}:{feeling})")
            if is_regular:
                reasons.append("우리단골")
            reasons.append(f"{label} 수요")
            exp = item.get("expires_at")
            hours_left = round((float(exp) - now) / 3600, 1) if isinstance(exp, (int, float)) and exp > now else None
            cand = {
                "name": name,
                "short_name": short_name,
                "lives_in": h.get("lives_in"),
                "item_label": label,
                "sku": sku,
                "product": str(item.get("name") or "")[:40],
                "grade": item.get("grade"),
                "price": item.get("price"),
                "hours_left": hours_left,
                "score": score,
                "competitor_unhappy": comp_unhappy,
                "regular": is_regular,
                "why": " + ".join(reasons),
                "thinking": thinking[:70],
            }
            if best is None or cand["score"] > best["score"]:
                best = cand
        if best is not None:
            targets.append(best)

    targets.sort(key=lambda x: (-x["score"], _sku_rank(x["sku"]), x["name"]))
    market_day = bool(village.get("market_day")) if isinstance(village, dict) else False
    payday = bool(village.get("payday")) if isinstance(village, dict) else False
    ad = build_forum_ad_155(catalog_items or [], targets, now, market_day=market_day, payday=payday)

    return {
        "at": time.strftime("%F %H:%M", time.localtime(now)),
        "ts": int(now),
        "weekday": (village or {}).get("weekday"),
        "part": (village or {}).get("part"),
        "weather": (village or {}).get("weather"),
        "market_day": market_day,
        "payday": payday,
        "in_town_count": len(in_town),
        "matched_count": len(targets),
        "targets": targets[:12],
        "unmet_in_town": unmet.most_common(8),
        "forum_ad_155": ad,
        "forum_ad_len": len(ad),
    }


def write(now=None, fetch=None):
    now = now or time.time()
    fetch = fetch or get
    village = fetch("/api/village")
    try:
        items = json.loads((R / "public" / "catalog.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        items = []
    try:
        profiles = json.loads((R / "buyer_profiles.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        profiles = {}
    out = compute(now, village, items, profiles)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)
    return out


if __name__ == "__main__":
    print(json.dumps(write(), ensure_ascii=False, indent=1))
