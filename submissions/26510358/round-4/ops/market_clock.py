"""Market clock: wake the agent when the market changes, not on a fixed beat (11-30 13:05, owner).

Why: the agent ran every ~3 min all day (120 s work-mode sleeps) yet still woke 2 min after the 11:23 supply window
opened and caught it in its last seconds; at 12:45 its quotes hit 429. The market's real beat is the supply window:
15 openings 08:03-12:45 came every 16-24 min (median ~20.5) and each stayed open ~2.5 min. A fixed sleep cannot hit a
window that drifts by +-3 min, so the desk calls pulse() every 60 s: it reads the ledger's newest entries, sees whether
supply is happening right now (open_now), and estimates the next opening from the recent bursts. ops/llm_shim.py then
bends each sleep the agent asks for:
  - window open now            -> sleep at most 20 s (the agent is mid-restock; tell it the window is open),
  - inside the wake zone       -> at most 45 s (zone = estimate -270 s .. estimate +240 s, the observed drift),
  - the sleep would cross the zone start -> wake at the zone start,
  - well before the zone, no re-forge pending -> stretch short sleeps to 240 s (a forum post is allowed every 300 s,
    so one run per ~5 min keeps the forum cadence; 120 s sleeps between windows only re-read the same status).
Writes ops/market_clock.json. Ledger ts is the market's clock; everything is converted to our clock through the
newest entry (our clock has run ~155 s ahead of the market's).
"""
import json
import statistics
import time
import urllib.request
from pathlib import Path

R = Path(__file__).resolve().parent.parent
OUT = R / "ops" / "market_clock.json"
MARKET = "https://market.ourolabs.ai"
EARLY, LATE, GAP = 270, 240, 300          # wake zone around the estimate; a burst ends after 300 s without supply


SERVER = {"skew": None}                   # our clock - the market server's clock, from its HTTP Date header


def _get(path):
    with urllib.request.urlopen(MARKET + path, timeout=10) as r:
        d = r.headers.get("Date")
        if d:
            from email.utils import parsedate_to_datetime
            SERVER["skew"] = time.time() - parsedate_to_datetime(d).timestamp()
        return json.loads(r.read())


def _load():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pulse(now=None, entries=None):
    """entries: ledger rows for tests; otherwise the newest ~500 rows from the market."""
    now = now or time.time()
    if entries is None:
        last = _get("/api/ledger?after=-1")
        seq = last[-1]["seq"] if last else 0
        back = 500 if _load().get("starts_market") else 2500      # first run: ~6 h of rows to learn the period
        entries, at = [], max(seq - back, 0)
        for _ in range(8):
            page = _get(f"/api/ledger?after={at}")
            if not page:
                break
            entries += page
            at = page[-1]["seq"]
            if at >= seq:
                break
        entries = entries or last
    if not entries:
        return None
    skew = SERVER["skew"] if SERVER["skew"] is not None else now - max(e.get("ts", 0) for e in entries)
    mnow = now - skew                                      # market clock now (11-30 13:04: ours ran 153 s ahead)
    old = _load()
    starts = [s for s in (old.get("starts_market") or []) if mnow - s <= 6 * 3600]
    sup = sorted(e["ts"] for e in entries if e.get("kind") == "supply")
    for t in sup:
        if not starts or t - max(starts) > GAP and t > max(starts):
            if not any(abs(t - s) <= GAP for s in starts):
                starts.append(t)
    starts = sorted(starts)[-16:]
    last_sup = sup[-1] if sup else old.get("last_supply_market")
    gaps = [b - a for a, b in zip(starts, starts[1:]) if 600 <= b - a <= 2400]
    period = statistics.median(gaps) if len(gaps) >= 2 else 1230
    open_now = bool(last_sup) and mnow - last_sup <= 75 and bool(starts) and mnow - starts[-1] <= 240
    nxt = starts[-1] + period if starts else None
    while nxt is not None and nxt < mnow - LATE:
        nxt += period
    out = {"at": int(now), "open_now": open_now, "period_s": int(period), "skew_s": round(skew),
           "starts_market": starts, "last_supply_market": last_sup}
    if open_now:
        out["opened_at"] = time.strftime("%H:%M:%S", time.localtime(starts[-1] + skew))
    if nxt is not None:
        n = nxt + skew
        out.update(next_open_ts=int(n), next_open=time.strftime("%H:%M:%S", time.localtime(n)),
                   zone=[int(n - EARLY), int(n + LATE)])
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    return out


def bend(seconds, now=None, clock=None, forge_pending=False):
    """The sleep to actually take for an asked sleep of `seconds`, and why ('' when unchanged)."""
    now = now or time.time()
    c = clock if clock is not None else _load()
    if not c or now - c.get("at", 0) > 180:                  # stale clock: leave the agent's choice alone
        return seconds, ""
    if c.get("open_now"):
        return (min(seconds, 20), "공급창이 지금 열려 있음 ({} 열림, 약 2.5분): 핵심 상품 pay_guard를 바로 할 것".format(
            c.get("opened_at", "?"))) if seconds > 20 else (seconds, "")
    z = c.get("zone")
    if not z:
        return seconds, ""
    if z[0] <= now <= z[1]:
        return (min(seconds, 45), f"공급창 예상 {c.get('next_open')} 전후: 45초마다 확인") if seconds > 45 else (seconds, "")
    if now < z[0] and now + seconds > z[0]:
        return max(10, int(z[0] - now)), f"공급창 예상 {c.get('next_open')}: 4분 30초 전에 깨움"
    if now < z[0] and seconds < 240 and not forge_pending:
        s = int(min(240, z[0] - now))
        if s > seconds:
            return s, f"다음 공급창 {c.get('next_open')}까지 시장 변화 없음: {s}초 잠 (포럼 5분 주기 유지)"
    return seconds, ""


if __name__ == "__main__":
    print(json.dumps(pulse(), ensure_ascii=False, indent=1))
