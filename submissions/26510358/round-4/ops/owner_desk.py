"""Owner desk: the numbers the owner's app shows, and the two things the owner may change, served at /owner/*.

The kit's mini app (scripts/round4/miniapp.py, read-only) serves only app/ and its own /api/*, and keeps nothing the
owner sets on the server. This small server sits next to it on 127.0.0.1:8801; the named tunnel sends
app.hermes-market.shop/owner/* here (path rule in ~/.cloudflared/hermes-shop.yml), so the page reaches it
on the same origin with the same access cookie (miniapp_access = .kit/app.key).

  GET  /owner/dash    funnel, experiments, winners, tokens, losses, limits, alerts (JSON)
  GET  /owner/chain   recent sales checked on Maroo (✓ per tx), on-chain balance, ledger wallet (also in dash's chain)
  POST /owner/limits  {max_loss_per_day, max_pay_per_call, max_pay_per_day, daily_tokens, note} -> owner_limits.json
                      (the page posts here on a kit without miniapp.save; with kit v5.3 it saves
                      app-data/owner_limits.json and apply_app_limits() copies it in)
  POST /owner/veto    {exp, action: stop|revert} -> owner_vetoes.jsonl (the app also tells the agent in the chat)
  GET  /owner/chatlog  read only: the chat the page kept before kit v5.3 (.kit/chatlog.jsonl) and the agent's cards
                      from its logs. Kit v5.3 keeps the chat itself (.kit/chat.jsonl) and the page keeps its cards
                      with miniapp.save("cards").
  GET  /owner/activity what the shop did that the owner cares about, newest first: customers' messages, the agent
                      speaking first (app_say) and its cards, experiments, tools it made, the owner's limit changes
  GET  /owner/pnl     income statement from the market's public ledger: our sales (settle), the cost of the units sold
                      (from our supply rows), disposals (expire), storage and fees, refunds (broken); ?days=1|7|0 (0: round) or ?day=YYYY-MM-DD; prev window, items, waste
  GET  /analysis      the analysis page (app/analysis/index.html, a static Next.js export built from analysis-web/) on the
                      same origin and cookie; the named tunnel sends /analysis here as it sends /owner/*. Its scripts
                      (/analysis/_next/...) are plain files the kit serves from app/.
  GET  /owner/harness is the harness running: loop, model, customers' A2A, memory, tools, market (each ok/warn/fail),
                      the last ReAct steps, and a timeline of what changed: tools (forge.jsonl), memory (notes.md),
                      skills (card.json), goal (git log of agent.json)

Sources (all written by the agent through its memory tool, formats fixed in agent.json's goal):
  notes.md   FUNNEL <YYYY-MM-DD HH:MM> m=<n> i=<n> c=<n> s=<n> today=<n>   (last one wins)
             EXP <YYYY-MM-DD HH:MM> stage=.. diff=.. change=.. judge=<HH:MM> result=..
             WIN <shop>|<card start>|<units>|<lines>|<price gap %>       (top 3 shops, then one line for "우리")
             LOSS <YYYY-MM-DD HH:MM> <sku> <credits>
             LEARNED <date> <lever> -> <effect>   (in RULES; lessons an experiment proved)
             WANTED <items>                       (fallback when wanted.jsonl is missing)
  wanted.jsonl  {ts, item, buyer}: goods customers asked for that we lacked (written by a2a_handler)
  market     GET /api/board (our rank) and /api/forum?role=shop (posts per shop, last hour), every 5 min in tick()
  logs/llm-shim.jsonl  token usage per model call (the shim reads owner_limits.json's daily_tokens as its cap)
"""
import http.cookies
import json
import urllib.parse
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import rank_review

R = Path(os.environ.get("DESK_ROOT") or Path(__file__).resolve().parent.parent)   # round-4; DESK_ROOT for a preview
PORT = int(os.environ.get("DESK_PORT", "8801"))
DEFAULT_LIMITS = {"max_loss_per_day": 30000, "max_pay_per_call": 20000, "max_pay_per_day": 200000,
                  "daily_tokens": 15_000_000, "note": "", "set_at": ""}
BOUNDS = {"max_loss_per_day": (0, 200_000), "max_pay_per_call": (0, 600_000), "max_pay_per_day": (0, 1_000_000),
          "daily_tokens": (0, 100_000_000)}
STAGES = [("m", "시장 정산"), ("i", "문의"), ("c", "결제서"), ("s", "정산")]
STUCK_ALERT_S = 2 * 3600

FUNNEL = re.compile(r"FUNNEL (\d{4}-\d\d-\d\d \d\d:\d\d) m=(\d+) i=(\d+) c=(\d+) s=(\d+)(?: today=(\d+))?")
REVIEW_FUNNEL = re.compile(r"REVIEW (\d{4}-\d\d-\d\d \d\d:\d\d).*?funnel=(\d+)/(\d+)/(\d+)/(\d+)")
EXP = re.compile(r"^EXP (\d{4}-\d\d-\d\d \d\d:\d\d) (.*)$", re.M)
EXP_KEYS = re.compile(r"(stage|diff|change|judge|result)=(.*?)(?=\s+(?:stage|diff|change|judge|result)=|$)")
WIN = re.compile(r"^WIN (.+)$", re.M)
LOSS = re.compile(r"LOSS (\d{4}-\d\d-\d\d) \d\d:\d\d \S+ (\d+)")
LEARNED = re.compile(r"^.*?LEARNED (.+)$", re.M)
WANTED_LINE = re.compile(r"^WANTED (.+)$", re.M)
MARKET = os.environ.get("MARKET", "https://market.ourolabs.ai").rstrip("/")
SHOP_NAME = os.environ.get("NAME", "Hermes Shop")


def read(p, default=""):
    try:
        return (R / p).read_text(encoding="utf-8")
    except OSError:
        return default


AUTO_PCT = {"max_pay_per_day": 4.0, "max_pay_per_call": 1.0, "max_loss_per_day": 0.6}   # % of wallet credits
CREDITS = re.compile(r"REVIEW \d{4}-\d\d-\d\d \d\d:\d\d credits=(\d+)")


def credits_now():
    """Wallet credits from the agent's latest REVIEW line (the desk holds no shop token)."""
    found = CREDITS.findall(read("notes.md"))
    return int(found[-1]) if found else None


def limits():
    """The owner's ceilings. mode "auto" (11-28): money ceilings follow the wallet, auto_pct % of the latest REVIEW
    credits, so they shrink when the shop loses and grow when it earns; tokens stay as set."""
    try:
        saved = json.loads(read("owner_limits.json", "{}"))
    except ValueError:
        saved = {}
    out = {k: saved.get(k, v) for k, v in DEFAULT_LIMITS.items()}
    out["mode"] = saved.get("mode", "fixed")
    out["min_balance"] = int(saved.get("min_balance", 1_000_000))
    out["round_end_estimate"] = str(saved.get("round_end_estimate", ""))
    if saved.get("req_at"):
        out["req_at"] = saved["req_at"]
    pct = dict(AUTO_PCT, **(saved.get("auto_pct") or {}))
    out["auto_pct"] = pct
    cr = credits_now()
    if out["mode"] == "auto" and cr:
        for k, p in pct.items():
            lo, hi = BOUNDS[k]
            out[k] = max(lo, min(hi, int(cr * float(p) / 100)))
        out["auto_from_credits"] = cr
    return out


_app = {"limits_error": None}


def apply_app_limits():
    """The page's limits from kit v5.3 (miniapp.save("owner_limits", {at, ...}) -> app-data/owner_limits.json), applied
    once per `at` through the same bounds as POST /owner/limits. Readers keep reading owner_limits.json."""
    try:
        req = json.loads(read("app-data/owner_limits.json", "null"))
    except ValueError:
        req = None
    if not isinstance(req, dict) or not req.get("at"):
        return
    try:
        cur = json.loads(read("owner_limits.json", "{}"))
    except ValueError:
        cur = {}
    if cur.get("req_at") == req["at"]:
        return
    with _lock:
        try:
            v = dict(clean_limits(req), req_at=req["at"])
        except (TypeError, ValueError) as e:
            _app["limits_error"] = {"at": req["at"], "error": str(e)}
            return
        tmp = R / "owner_limits.json.tmp"
        tmp.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(R / "owner_limits.json")
        _app["limits_error"] = None


def materialize_limits():
    """In auto mode write the computed ceilings into owner_limits.json, which pay_guard and the agent read."""
    try:
        saved = json.loads(read("owner_limits.json", "{}"))
    except ValueError:
        return
    if saved.get("mode") != "auto":
        return
    cur = limits()
    new = dict(saved, **{k: cur[k] for k in AUTO_PCT}, auto_from_credits=cur.get("auto_from_credits"))
    if new != saved:
        (R / "owner_limits.json").write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")


AGENT_KEYS = ("max_loss_per_day", "max_pay_per_call", "max_pay_per_day")


def agent_limits(now=None):
    """The agent's own operating limits (agent_limits.json, written by the agent each REVIEW), clamped to the owner's
    ceilings in owner_limits.json. The owner sets how far the agent may go; the agent sets how far it goes today."""
    now = now or time.time()
    try:
        a = json.loads(read("agent_limits.json", "{}"))
    except ValueError:
        a = {}
    if not isinstance(a, dict) or not a:
        return None
    ceil = limits()
    out = {"reason": str(a.get("reason") or "")[:300], "set_at": str(a.get("set_at") or ""), "over_ceiling": []}
    for k in AGENT_KEYS:
        try:
            v = int(a.get(k))
        except (TypeError, ValueError):
            continue
        if v > ceil[k]:
            out["over_ceiling"].append(k)
        out[k] = max(0, min(v, ceil[k]))
    try:
        out["age_min"] = int((now - time.mktime(time.strptime(out["set_at"][:16], "%Y-%m-%d %H:%M"))) // 60)
    except ValueError:
        out["age_min"] = None
    return out


def clean_limits(body):
    """Owner input at a trust boundary: whole numbers inside BOUNDS, a short note. Raises ValueError."""
    out = limits()
    for k, (lo, hi) in BOUNDS.items():
        if k in body:
            v = int(body[k])
            if not lo <= v <= hi:
                raise ValueError(f"{k} must be {lo}..{hi}")
            out[k] = v
    if "note" in body:
        out["note"] = str(body["note"]).strip()[:500]
    if "min_balance" in body:
        v = int(body["min_balance"])
        if not 0 <= v <= 5_000_000:
            raise ValueError("min_balance must be 0..5000000")
        out["min_balance"] = v
    if body.get("mode") in ("auto", "fixed"):
        out["mode"] = body["mode"]
    if isinstance(body.get("auto_pct"), dict):
        pct = {}
        for k in AUTO_PCT:
            v = float(body["auto_pct"].get(k, out["auto_pct"][k]))
            if not 0 <= v <= 20:
                raise ValueError(f"auto_pct.{k} must be 0..20")
            pct[k] = v
        out["auto_pct"] = pct
    out["set_at"] = time.strftime("%Y-%m-%d %H:%M")
    out.pop("auto_from_credits", None)
    return out


def parse_funnel(notes):
    try:     # 12-02 16:50 change control: the harness computes the funnel (ops/funnel.json); notes FUNNEL only as fallback
        f = json.loads((R / "ops" / "funnel.json").read_text(encoding="utf-8"))
        age = time.time() - time.mktime(time.strptime(f["at"], "%Y-%m-%d %H:%M"))
        result = {k: f[k] for k in ("at", "m", "i", "c", "s", "today")}
        result.update({k: f[k] for k in ("checkout_trace", "trace_summary") if k in f})
        result["stale"] = age >= 1800
        return result
    except (OSError, ValueError, KeyError):
        pass
    found = list(FUNNEL.finditer(notes))
    if found:
        at, m, i, c, s, today = found[-1].groups()
        return {"at": at, "m": int(m), "i": int(i), "c": int(c), "s": int(s),
                "today": int(today) if today is not None else None}
    found = list(REVIEW_FUNNEL.finditer(notes))
    if found:
        at, m, i, c, s = found[-1].groups()
        return {"at": at, "m": int(m), "i": int(i), "c": int(c), "s": int(s), "today": None}
    return None


def blocked_stage(f):
    """The first stage that is 0 while the one before it is not: the funnel's problem (agent.json goal, FUNNEL)."""
    if not f or f.get("stale"):
        return None
    for (prev, _), (key, _) in zip(STAGES, STAGES[1:]):
        if f[prev] > 0 and f[key] == 0:
            return key
    return None


BEFORE = re.compile(r"이전 (\d+/\d+/\d+/\d+)")
COUNTS = re.compile(r"^(\d+/\d+/\d+/\d+)")
ANY_FUNNEL = re.compile(r"FUNNEL (\d{4}-\d\d-\d\d \d\d:\d\d)(?: KST)?.*?(?:m=(\d+) i=(\d+) c=(\d+) s=(\d+)"
                        r"|market≈?(\d+)/inquiries=(\d+)/checkouts=(\d+)/settles=(\d+))")
_fh = {"head": None, "rows": []}


def funnel_history(notes):
    """Every FUNNEL line notes.md ever held. The agent rewrites its one FUNNEL line, but each version is in git (the
    hourly record commits), so the baseline an experiment started from is read back from there; no file of our own."""
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=R, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = ""
    if head and head != _fh["head"]:
        try:
            log = subprocess.run(["git", "log", "-n", "400", "--format=", "-p", "--unified=0", "--", "notes.md"], cwd=R,
                                 capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            log = ""
        _fh.update(head=head, rows=[ln[1:] for ln in log.splitlines() if ln.startswith(("+FUNNEL ", "-FUNNEL "))])
    out = {}
    for line in _fh["rows"] + [x.group(0) for x in FUNNEL.finditer(notes)]:
        m = ANY_FUNNEL.search(line)
        if m:
            g = [x for x in m.groups()[1:] if x is not None]
            out[m.group(1)] = "/".join(g)
    return sorted(out.items())


def parse_experiments(notes, vetoes):
    out, hist = [], [{"at": a, "f": f, "src": "FUNNEL"} for a, f in funnel_history(notes)]
    for at, rest in EXP.findall(notes):
        e = {"at": at, **{k: v.strip() for k, v in EXP_KEYS.findall(rest)}}
        res = e.get("result", "")
        e["state"] = "kept" if "kept" in res else "reverted" if "reverted" in res else "open"
        # baseline: what the agent wrote as 이전 a/b/c/d, else the last funnel the desk saw at or before the start
        b = BEFORE.search(res)
        t0 = time.mktime(time.strptime(at, "%Y-%m-%d %H:%M"))      # a baseline older than 3 h says nothing about the start
        before = [r for r in hist if r.get("at", "") <= at and t0 - time.mktime(time.strptime(r["at"], "%Y-%m-%d %H:%M")) <= 3 * 3600]
        if b:
            e["baseline"], e["baseline_src"] = b.group(1), "에이전트가 적은 이전 값"
        elif before:
            e["baseline"], e["baseline_src"] = before[-1]["f"], f"{before[-1]['src']} {before[-1]['at']}"
        r = COUNTS.match(res)
        if r:
            e["outcome"] = r.group(1)
        e["evidence"] = [f"EXP {at} {rest.strip()}"[:300]] + [f"{x['src']} {x['at']} 시장/문의/결제서/정산 {x['f']}" for x in before[-1:]]
        if at in vetoes:
            e["veto"] = vetoes[at]
        out.append(e)
    return out[-4:]


def parse_winners(notes):
    rows = []
    for line in WIN.findall(notes)[-4:]:
        p = [x.strip() for x in line.split("|")]
        if len(p) >= 5:
            rows.append({"shop": p[0], "card": p[1][:80], "units": p[2], "lines": p[3], "gap": p[4]})
    return rows


def parse_learned(notes):
    return [x.strip() for x in LEARNED.findall(notes)][-6:]


def wanted(now, notes):
    """Top 5 goods customers asked for in the last 24 h that we lacked: wanted.jsonl, else the agent's WANTED line."""
    n = {}
    for line in read("wanted.jsonl").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and now - float(r.get("ts") or r.get("at") or 0) <= 86400 and str(r.get("item") or "").strip():
            k = str(r["item"]).strip()[:40]
            n[k] = n.get(k, 0) + 1
    if n:
        return {"source": "wanted.jsonl", "items": [{"item": k, "n": v} for k, v in sorted(n.items(), key=lambda kv: -kv[1])[:5]]}
    lines = WANTED_LINE.findall(notes)
    return {"source": "notes.md", "items": [{"item": lines[-1].strip()[:200], "n": None}]} if lines else {"source": None, "items": []}


RANKS = R / ".kit" / "desk_rank.json"
_mkt = {"at": 0, "rank": None, "of": None, "forum": None, "error": ""}


def get_json(path):
    import urllib.request
    with urllib.request.urlopen(MARKET + path, timeout=10) as r:
        return json.loads(r.read())


def count_talks(talks, now):
    """Messages customers' agents sent each shop in the last hour (GET /api/talks: who wrote to whom, no words)."""
    n = {}
    for t in talks if isinstance(talks, list) else []:
        if isinstance(t, dict) and t.get("from_role") == "buyer" and now - float(t.get("ts") or 0) <= 3600:
            n[str(t.get("to"))] = n.get(str(t.get("to")), 0) + 1
    top = sorted(n.items(), key=lambda kv: -kv[1])[:3]
    return {"ours": n.get(SHOP_NAME, 0), "top": [{"shop": k, "n": v} for k, v in top], "shops": len(n)}


def thin(hist, n):
    """At most n points for the chart: every k-th change, always the first and the last."""
    if len(hist) <= n:
        return hist
    k = -(-len(hist) // n)
    return hist[::k] + ([hist[-1]] if (len(hist) - 1) % k else [])


def refresh_market(now=None, board=None, forum=None, talks=None):
    """Our board rank (with a history of changes) and shop forum posts in the last hour. Network only here."""
    now = now or time.time()
    board_given = board is not None
    try:
        talks = talks if talks is not None else [] if board_given else get_json("/api/talks")   # given board: a test
        board = board if board is not None else get_json("/api/board")
        forum = forum if forum is not None else get_json("/api/forum?role=shop")
    except Exception as e:                                 # the market being slow must not break the desk
        _mkt["error"] = f"{type(e).__name__}: {e}"[:120]
        return _mkt
    shops = board.get("shops", board) if isinstance(board, dict) else board
    ranked = [x for x in shops if isinstance(x, dict) and x.get("rank")]
    me = next((x for x in ranked if x.get("name") == SHOP_NAME), None)
    posts = {}
    for p in forum if isinstance(forum, list) else []:
        if isinstance(p, dict) and now - float(p.get("ts") or 0) <= 3600:
            a = str(p.get("author") or "?")
            posts[a] = posts.get(a, 0) + 1
    top = sorted(posts.items(), key=lambda kv: -kv[1])[:3]
    with _lock:
        try:
            hist = json.loads(RANKS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            hist = []
        if me and (not hist or hist[-1][1] != me["rank"]):
            hist = (hist + [[int(now), me["rank"]]])[-20000:]   # every change since the desk started (was 50)
            RANKS.parent.mkdir(exist_ok=True)
            RANKS.write_text(json.dumps(hist), encoding="utf-8")
        if me and isinstance(board, dict):
            rank_review.record(R, now, board.get("round"), SHOP_NAME, ranked, hist)
    _mkt.update(at=int(now), rank=me and me["rank"], of=len(ranked), history=thin(hist, 400), error="", talks=count_talks(talks, now),
                forum={"ours": posts.get(SHOP_NAME, 0), "top": [{"shop": k, "n": v} for k, v in top]})
    return _mkt


def loss_today(notes, day):
    return sum(int(n) for d, n in LOSS.findall(notes) if d == day)


_tok = {"key": None, "val": 0}


def tokens_today(day):
    """Total tokens in logs/llm-shim.jsonl for the local day; re-read only when the file changed."""
    f = R / "logs" / "llm-shim.jsonl"
    try:
        st = f.stat()
    except OSError:
        return 0
    key = (day, st.st_mtime, st.st_size)
    if _tok["key"] != key:
        n = 0
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if time.strftime("%F", time.localtime(r.get("ts", 0))) == day:
                    n += (r.get("usage") or {}).get("total_tokens") or 0
        _tok.update(key=key, val=n)
    return _tok["val"]


def vetoes():
    out = {}
    for line in read("owner_vetoes.jsonl").splitlines():
        try:
            v = json.loads(line)
            out[v["exp"]] = v["action"]
        except (ValueError, KeyError):
            continue
    return out


STATE = R / ".kit" / "desk_state.json"
_lock = threading.Lock()


def track_stuck(stage, now):
    """Remember since when the funnel has been blocked at the same stage (the agent keeps only the last FUNNEL line)."""
    with _lock:
        try:
            st = json.loads(STATE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        if st.get("stage") != stage or "since" not in st:
            st = {"stage": stage, "since": now}
            STATE.parent.mkdir(exist_ok=True)
            STATE.write_text(json.dumps(st), encoding="utf-8")
        return st["since"]


def dash(now=None, notes=None):
    now = now or time.time()
    day = time.strftime("%F", time.localtime(now))
    notes = read("notes.md") if notes is None else notes
    lim = limits()
    f = parse_funnel(notes)
    stage = blocked_stage(f)
    since = track_stuck(stage, now)
    tok, loss = tokens_today(day), loss_today(notes, day)
    settles = f["today"] if f else None
    alerts = []
    if stage and now - since >= STUCK_ALERT_S:
        name = dict(STAGES)[stage]
        alerts.append({"kind": "stuck", "key": f"stuck-{stage}-{int(since)}",
                       "text": f"최근 60분 {name} 0건이라는 관측이 {int((now - since) // 3600)}시간째 이어졌습니다."})
    if lim["max_loss_per_day"] and loss >= 0.8 * lim["max_loss_per_day"]:
        alerts.append({"kind": "loss", "key": f"loss-{day}",
                       "text": f"오늘 처분 손실 {loss:,} / 한도 {lim['max_loss_per_day']:,} credits (80% 이상)."})
    if lim["daily_tokens"] and tok >= lim["daily_tokens"]:
        alerts.append({"kind": "tokens", "key": f"tokens-{day}",
                       "text": f"오늘 토큰 {tok:,}개로 상한에 닿았습니다. 에이전트는 내일까지 잡니다(손님 응대는 계속)."})
    return {"ts": int(now), "funnel": f and dict(f, blocked=stage, blocked_since=int(since) if stage else None),
            "stages": STAGES, "experiments": parse_experiments(notes, vetoes()), "winners": parse_winners(notes),
            "tokens": {"today": tok, "cap": lim["daily_tokens"],
                       "per_settle": round(tok / settles) if settles else None, "settles_today": settles},
            "loss_today": loss, "limits": lim, "agent_limits": agent_limits(now), "alerts": alerts,
            "learned": parse_learned(notes), "wanted": wanted(now, notes), "checks": checks(), "benchmark": benchmark(),
            "market": {k: _mkt.get(k) for k in ("at", "rank", "of", "history", "forum", "error")},
            "wake": next_wake(now), "chain": chain_proof(now)}


def next_wake(now):
    """When the agent wakes if its last move was sleep (the header shows it), else None."""
    last = (jsonl("logs/react.jsonl", 1) or [{}])[-1]
    if last.get("action") != "sleep":
        return None
    wake = last.get("ts", 0) + float((last.get("args") or {}).get("seconds") or 0)
    return int(wake) if wake > now else None


def permission_of(text):
    """The few fields of a tool's permission.yml the app shows (flat keys and one-line [a, b] lists; no yaml module)."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\w+):\s*(.*)$", line)
        if not m or m.group(2) == "":
            continue
        k, v = m.groups()
        out[k] = [x.strip() for x in v.strip("[]").split(",") if x.strip()] if v.startswith("[") else v.strip()
    return out


def tools_registry(now=None):
    """Every tool the agent has: what it is for, what it may touch, how often it ran, its versions and test results,
    and recent failed calls. Read only: tools/*/permission.yml, tools/index.json, logs/forge.jsonl, logs/react.jsonl."""
    now = now or time.time()
    try:
        stats = json.loads(read("tools/index.json", "{}"))
    except ValueError:
        stats = {}
    forges = {}
    for f in jsonl("logs/forge.jsonl", 500):
        forges.setdefault(str(f.get("tool")), []).append({"ts": f.get("ts"), "version": f.get("version"), "passed": bool(f.get("passed")),
                                                          "error": str(f.get("error") or "")[:200] or None})
    errors = {}
    for x in jsonl("logs/react.jsonl", 600):
        obs = str(x.get("observation", ""))
        if '"ok": false' in obs[:200]:
            m = re.search(r'"error":\s*"([^"]{0,160})', obs)
            errors.setdefault(str(x.get("action")), []).append({"ts": x.get("ts"), "error": m.group(1) if m else "실패"})
    out = []
    for d in sorted((R / "tools").glob("*/permission.yml")):
        p = permission_of(d.read_text(encoding="utf-8"))
        name = d.parent.name
        write = [w for w in p.get("write") or [] if not w.startswith("tmp/")]
        access = "pay" if "pay" in (p.get("wallet") or []) else "write" if write else "read"
        hist = sorted(forges.get(name, []), key=lambda f: f["ts"] or 0, reverse=True)[:12]
        errs = errors.get(name, [])[-5:]
        st = stats.get(name) or {}
        state = "check" if (hist and not hist[0]["passed"]) or (errs and now - (errs[-1]["ts"] or 0) < 3600) else "ok"
        out.append({"name": name, "description": str(p.get("description", ""))[:300], "version": p.get("version"),
                    "access": access, "network": p.get("network") or [], "write": write,
                    "pay_limit": int(p["pay_limit"]) if str(p.get("pay_limit", "")).isdigit() else None,
                    "uses": st.get("uses", 0), "fails": st.get("fails", 0), "last": st.get("last"),
                    "state": state, "versions": hist, "errors": errs})
    out.sort(key=lambda t: -(t["uses"] or 0))
    return {"ts": int(now), "tools": out}


def trace(frm, to):
    """The loop's steps between two times (an owner's message and the agent's reply): action and thought only, no args
    or observations (wallet ids, raw market data)."""
    rows = [x for x in jsonl("logs/react.jsonl", 3000) if frm <= x.get("ts", 0) <= to]
    return {"from": frm, "to": to, "steps": [{"ts": x.get("ts"), "action": str(x.get("action", ""))[:40],
                                              "thought": str(x.get("thought", ""))[:200]} for x in rows[-30:]],
            "more": max(0, len(rows) - 30)}


def jsonl(name, last=None):
    rows = []
    for line in read(name).splitlines()[-last if last else 0:]:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            rows.append(r)
    return rows


def ago(ts, now):
    if not ts:
        return "기록 없음"
    s = max(0, int(now - ts))
    return f"{s}초 전" if s < 90 else f"{s // 60}분 전" if s < 5400 else f"{s // 3600}시간 전"


def card_lines(text):
    try:
        c = json.loads(text)
    except ValueError:
        return []
    return [f"설명: {str(c.get('description', ''))[:120]}"] + [
        f"스킬: {k.get('name')}: {str(k.get('description', ''))[:80]}" for k in c.get("skills") or [] if isinstance(k, dict)]


SNAPS = {"memory": ("notes.md", lambda t: [x for x in t.splitlines() if x.strip()]), "skill": ("card.json", card_lines)}


def track_changes(now):
    """notes.md (memory) and card.json (skills) keep no history: snapshot both and log the lines that came and went."""
    changes = R / ".kit" / "desk_changes.jsonl"
    with _lock:
        try:
            snap = json.loads((R / ".kit" / "desk_snap.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            snap = {}
        logged = False
        for kind, (name, lines_of) in SNAPS.items():
            new = lines_of(read(name))
            old = snap.get(kind)
            if old is not None and new != old:
                added = [x for x in new if x not in old]
                removed = [x for x in old if x not in new]
                if added or removed:
                    changes.parent.mkdir(exist_ok=True)
                    with changes.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"ts": int(now), "kind": kind, "file": name, "added": added[:8],
                                             "removed": removed[:8]}, ensure_ascii=False) + "\n")
                    logged = True
            snap[kind] = new
        (R / ".kit").mkdir(exist_ok=True)
        (R / ".kit" / "desk_snap.json").write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
        if logged and changes.stat().st_size > 2_000_000:                 # ponytail: crude cap, keep the newest half
            lines = changes.read_text(encoding="utf-8").splitlines()
            changes.write_text("\n".join(lines[len(lines) // 2:]) + "\n", encoding="utf-8")


def goal_changes():
    try:
        out = subprocess.run(["git", "log", "-12", "--format=%ct|%h|%s", "--", "agent.json"], cwd=R, capture_output=True,
                             text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    rows = []
    for line in out.splitlines():
        ts, h, subj = (line.split("|", 2) + ["", ""])[:3]
        rows.append({"ts": int(ts or 0), "kind": "goal", "title": f"goal {h}", "added": [subj[:200]], "removed": []})
    return rows


def harness(now=None):
    now = now or time.time()
    lim = limits()
    steps = jsonl("logs/react.jsonl", 400)
    last = steps[-1] if steps else {}
    wake = last.get("ts", 0) + float((last.get("args") or {}).get("seconds") or 0) if last.get("action") == "sleep" else 0
    loop_age = now - last.get("ts", 0)
    hour = [x for x in steps if now - x.get("ts", 0) <= 3600]
    shim = jsonl("logs/llm-shim.jsonl", 60)
    m = shim[-1] if shim else {}
    errs = sum(1 for x in shim if x.get("status") != 200)
    tools = {}
    try:
        tools = json.loads(read("tools/index.json", "{}"))
    except ValueError:
        pass
    forges = jsonl("logs/forge.jsonl")
    cust = jsonl("customers.jsonl")
    notes = read("notes.md")
    day = time.strftime("%F", time.localtime(now))
    tok = tokens_today(day)

    def row(key, name, state, value, detail, meter=None, **extra):
        """One part of the harness: a short value the page shows big, an optional 0..1 meter, the rest on tap."""
        return {"key": key, "name": name, "state": state, "value": value, "detail": detail, "meter": meter, **extra}

    a2a_last = (tools.get("a2a_handler") or {}).get("last", 0)
    ours_hour = sum(1 for c in cust if now - c.get("ts", 0) <= 3600)
    talks = _mkt.get("talks") or {}
    fails = sum((v or {}).get("fails", 0) for v in tools.values())
    lf = forges[-1] if forges else {}
    health = [
        row("loop", "ReAct 루프", "ok" if loop_age < 1500 or now < wake + 300 else "fail",
            "잠자는 중" if wake > now else "깨어 있음",
            f"마지막 행동 {last.get('action', '-')} ({ago(last.get('ts'), now)}), 지난 1시간 {len(hour)}걸음"
            + (f", {int((wake - now) // 60) + 1}분 뒤 깨어남" if wake > now else ""), wake=int(wake) if wake > now else None),
        row("model", "모델", "fail" if not m else "warn" if m.get("status") != 200 or errs >= 10 or tok >= lim["daily_tokens"] else "ok",
            m.get("model", "-"), f"마지막 호출 {ago(m.get('ts'), now)}, 최근 60회 중 오류 {errs}회. 오늘 토큰 {tok:,} / {lim['daily_tokens']:,}",
            min(1, tok / lim["daily_tokens"]) if lim["daily_tokens"] else None),
        row("talks", "손님 대화", "ok" if ours_hour else "warn", f"1시간 {max(talks.get('ours', 0), ours_hour)}건",
            f"손님 에이전트가 A2A로 보낸 메시지. 우리 응답 도구 a2a_handler 마지막 {ago(a2a_last, now)}, 누적 {len(cust)}건. "
            "다른 가게 수는 시장 집계(/api/talks)", bars=[{"shop": "우리", "n": max(talks.get("ours", 0), ours_hour)}] + talks.get("top", [])),
        row("memory", "메모리", "ok" if len(notes) <= 3000 else "warn", f"{len(notes):,}자",
            f"notes.md, 매 실행 프롬프트에 들어가는 마지막 3,000자. 마지막 수정 "
            f"{ago((R / 'notes.md').stat().st_mtime if (R / 'notes.md').exists() else 0, now)}", min(1, len(notes) / 3000)),
        row("tools", "도구", "ok" if not any(not f.get("passed") for f in forges[-3:]) else "warn", f"{len(tools)}개",
            f"실패 누적 {fails}회. 마지막 제작 {lf.get('tool', '-')} v{lf.get('version', '-')}, 테스트 "
            f"{'통과' if lf.get('passed') else '실패'} ({ago(lf.get('ts'), now)})" if lf else f"실패 누적 {fails}회"),
        row("market", "시장 순위", "fail" if _mkt.get("error") else "ok",
            f"{_mkt.get('rank') or '-'}위 / {_mkt.get('of') or '-'}", _mkt.get("error") or f"{ago(_mkt.get('at'), now)} 확인"),
    ]
    changes = [{"ts": f.get("ts", 0), "kind": "tool", "title": f"{f.get('tool')} v{f.get('version')}",
                "added": ["테스트 통과" if f.get("passed") else f"테스트 실패: {str(f.get('error'))[:160]}",
                          "network: " + ", ".join((f.get("permission") or {}).get("network") or [])], "removed": []}
               for f in forges[-30:]]
    changes += [dict(c, title=c.get("file", c["kind"])) for c in jsonl(".kit/desk_changes.jsonl", 60)]
    changes += goal_changes()
    changes.sort(key=lambda c: -c.get("ts", 0))
    return {"ts": int(now), "health": health,
            "pulse": [[int(x.get("ts", 0)), x.get("action")] for x in hour],
            "steps": [{"ts": x.get("ts"), "action": x.get("action"), "thought": str(x.get("thought", ""))[:200],
                       "why": str((x.get("args") or {}).get("why", ""))[:120]} for x in steps[-15:][::-1]],
            "tools": [{"name": k, **(v or {})} for k, v in sorted(tools.items(), key=lambda kv: -(kv[1] or {}).get("uses", 0))],
            "changes": changes[:60]}



def chat_key(m):
    return f"card|{m.get('title')}" if m.get("who") == "card" else f"{m.get('who')}|{int(float(m.get('ts') or 0))}|{str(m.get('text'))[:80]}"


def agent_spoke():
    """What the agent said first (logs/app.jsonl) and the cards it sent (logs/react.jsonl): written by the kit even when
    no page was open, so the chat shows them after a kit restart wiped its memory or a card's page was closed."""
    out = [{"who": "agent", "text": r.get("said_first", ""), "ts": r.get("ts", 0), "first": True}
           for r in jsonl("logs/app.jsonl", 200) if r.get("said_first")]
    for r in jsonl("logs/react.jsonl", 3000):
        a = r.get("args") or {}
        if r.get("action") == "app_show_card" and a.get("title"):
            out.append({"who": "card", "id": "r" + str(int(r.get("ts", 0))), "title": str(a["title"]),
                        "text": str(a.get("body", "")), "ts": r.get("ts", 0)})
    return out


def chatlog(last=300):
    seen, out = set(), []
    for m in sorted(jsonl(".kit/chatlog.jsonl", last) + agent_spoke(), key=lambda m: float(m.get("ts") or 0)):
        k = chat_key(m)
        if k not in seen:
            seen.add(k)
            out.append(m)
    return out[-last:]



def profiles():
    """buyer_profiles.json as written by the server (read only, nothing recomputed here). Missing or broken: {}."""
    try:
        d = json.loads(read("buyer_profiles.json") or "{}")
    except ValueError:
        return {}
    return d if isinstance(d, dict) and isinstance(d.get("buyers", {}), dict) else {}


def profile_of(b):
    """The few fields the customer list shows, from one buyer_profiles entry."""
    b = b if isinstance(b, dict) else {}
    try:
        aff = max(-1.0, min(1.0, float(b["affinity"]))) if b.get("affinity") is not None else None
    except (TypeError, ValueError):
        aff = None
    mood = b.get("mood") if isinstance(b.get("mood"), dict) else None
    return {"affinity": aff, "tier": b.get("tier"), "open_issue": b.get("open_issue") or None, "mood": mood}


def customers(now=None, who=None):
    """customers.jsonl grouped by buyer (claimed_from): visits, conversations, days, checkouts and the replies that
    repeated themselves. With who, that buyer's whole conversation."""
    now = now or time.time()
    by = {}
    for c in jsonl("customers.jsonl"):
        c["at"] = c.get("at") or c.get("ts") or 0
        by.setdefault(str(c.get("claimed_from") or "이름 없음"), []).append(c)
    reply = lambda c: str((c.get("reply") or {}).get("reply", "") if isinstance(c.get("reply"), dict) else c.get("reply") or "")
    checkouts = lambda c: len((c.get("response_data") or {}).get("checkouts") or [])
    bp = profiles()
    pb = bp.get("buyers") or {}
    if who is not None:
        b = pb.get(who) if isinstance(pb.get(who), dict) else {}
        claims = [c for c in b.get("claims") or [] if isinstance(c, dict)][-30:]
        return {"who": who, **profile_of(b), "card": b.get("card"), "claims": claims, "messages": [{"ts": c["at"], "text": str(c.get("text", ""))[:600], "reply": reply(c)[:600],
                                          "checkouts": checkouts(c), "task": str(c.get("task_id") or "")[:8]} for c in by.get(who, [])[-60:]]}
    rows = []
    for name, cs in by.items():
        cs.sort(key=lambda c: c["at"])
        days = {time.strftime("%m-%d", time.localtime(c["at"])) for c in cs if c["at"]}
        convs = {c.get("task_id") for c in cs}
        repeats = sum(1 for a, b in zip(cs, cs[1:]) if reply(a) and reply(a) == reply(b) and a.get("task_id") == b.get("task_id"))
        rows.append({"who": name, "msgs": len(cs), "convs": len(convs), "days": len(days), "first": cs[0]["at"], "last": cs[-1]["at"],
                     "checkouts": sum(checkouts(c) for c in cs), "repeats": repeats,
                     "last_text": str(cs[-1].get("text", ""))[:160], "last_reply": reply(cs[-1])[:160], **profile_of(pb.get(name))})
    rows.sort(key=lambda r: -r["last"])
    summary = {"customers": len(rows), "returning": sum(r["convs"] > 1 for r in rows), "multi_day": sum(r["days"] > 1 for r in rows),
               "bought": sum(r["checkouts"] > 0 for r in rows), "repeats": sum(r["repeats"] for r in rows),
               "today": sum(r["last"] > now - 86400 for r in rows)}
    if bp:                                       # the server's own totals, as written; open_issues may be a count or a list
        oi = bp.get("open_issues")
        summary.update(tiers=bp.get("tiers") if isinstance(bp.get("tiers"), dict) else {}, affinity_avg=bp.get("affinity_avg"),
                       open_issues=len(oi) if isinstance(oi, list) else oi, profiles_at=bp.get("at"))
    summary["daily"] = jsonl("ops/customer_memory_daily.jsonl", 14)
    return {"summary": summary, "list": rows[:150]}


def activity(now=None, notes=None):
    now = now or time.time()
    notes = read("notes.md") if notes is None else notes
    ev = []
    for c in jsonl("customers.jsonl", 300):
        rep_ = c.get("reply") or {}
        ev.append({"ts": c.get("at") or c.get("ts") or 0, "kind": "customer", "title": f"{c.get('claimed_from') or '손님'}의 문의",
                   "text": str(c.get("text", ""))[:300], "more": str(rep_.get("reply", "") if isinstance(rep_, dict) else rep_)[:300]})
    for m in agent_spoke():
        ev.append({"ts": m["ts"], "kind": "say" if m["who"] == "agent" else "card",
                   "title": "에이전트가 먼저 말함" if m["who"] == "agent" else m["title"], "text": m["text"][:300]})
    for e in parse_experiments(notes, vetoes()):
        try:
            ts = time.mktime(time.strptime(e["at"], "%Y-%m-%d %H:%M"))
        except ValueError:
            continue
        ev.append({"ts": ts, "kind": "exp", "title": f"실험: {e.get('change', '')[:60]}",
                   "text": f"가설 {e.get('diff', '')}. 판정 {e.get('judge', '')}" + (f", 결과 {e['result']}" if e.get("result") else ""),
                   "state": e["state"]})
    for f in jsonl("logs/forge.jsonl", 100):
        ev.append({"ts": f.get("ts", 0), "kind": "tool", "title": f"도구 {'제작' if f.get('version') == 1 else '개선'}: {f.get('tool')} v{f.get('version')}",
                   "text": "테스트 통과" if f.get("passed") else f"테스트 실패: {str(f.get('error'))[:200]}"})
    lim = limits()
    if lim.get("set_at"):
        try:
            ev.append({"ts": time.mktime(time.strptime(lim["set_at"], "%Y-%m-%d %H:%M")), "kind": "owner", "title": "한도를 바꿈",
                       "text": lim.get("note") or ""})
        except ValueError:
            pass
    ev = [e for e in ev if now - float(e["ts"] or 0) <= 2 * 86400]
    ev.sort(key=lambda e: -float(e["ts"] or 0))
    return {"ts": int(now), "events": ev[:80]}


CHAIN_TTL, CHAIN_CHECK = 120, 20
_chain = {"at": 0, "value": None}


def chain_proof(now=None):
    """12-09 (MeshKit review: "completion is proven", and its superapp ledger lists only on-chain confirmed entries).
    The page's numbers come from the market's ledger; this checks them against Maroo: the shop wallet's balance, and
    for our last CHAIN_CHECK sales with a tx_hash, that the transfer landed (receipt status 1, sent to our wallet).
    Verified hashes are cached in .kit/chain_verified.json; the whole answer is kept CHAIN_TTL s. Never raises."""
    now = now or time.time()
    if _chain["value"] is not None and now - _chain["at"] < CHAIN_TTL:
        return _chain["value"]
    out = {"at": int(now), "checked": 0, "verified": 0, "failed": [], "error": "", "ledger": credits_now()}
    try:
        kit = str(R / "kit")
        if kit not in sys.path:
            sys.path.insert(0, kit)
        import maroo
        import urllib.request
        card = json.load(urllib.request.urlopen("http://127.0.0.1:8890/.well-known/agent-card.json", timeout=5))
        wallet = str((card.get("wallets") or {}).get("shop") or "").lower()
        out["wallet"] = wallet
        out["balance"] = maroo.balance(wallet) // 10 ** 15 if wallet else None
        cache_p = R / ".kit" / "chain_verified.json"
        try:
            ok = set(json.loads(cache_p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            ok = set()
        try:
            rows = json.loads(LEDGER.read_text(encoding="utf-8")).get("rows") or []
        except (OSError, ValueError, AttributeError):
            rows = []
        sales = [dict(r[2], ts=int(r[0])) for r in rows if isinstance(r, list) and len(r) == 3 and r[1] == "settle"
                 and str(r[2].get("tx_hash") or "").startswith("0x")][-CHAIN_CHECK:]
        out["sales"] = []
        for r in sales:
            h = r["tx_hash"]
            if h not in ok:
                rec = maroo.rpc("eth_getTransactionReceipt", h, timeout=5) or {}
                if rec.get("status") == "0x1" and str(rec.get("to") or "").lower() == wallet:
                    ok.add(h)
                else:
                    out["failed"].append(h)
            out["verified"] += h in ok
            out["sales"].append({"ts": r["ts"], "sku": r.get("sku"), "name": r.get("name"), "grade": r.get("grade"),
                                 "amount": r.get("amount"), "tx_hash": h, "tx_url": maroo.tx_url(h), "verified": h in ok})
        out["checked"] = len(sales)
        cache_p.write_text(json.dumps(sorted(ok)), encoding="utf-8")
    except Exception as e:                       # the page must still load when Maroo or the kit does not answer
        out["error"] = f"{type(e).__name__}: {e}"[:160]
    _chain.update(at=now, value=out)
    return out


LEDGER = R / ".kit" / "desk_ledger.json"
LEDGER_KINDS = ("supply", "settle", "expire", "broken", "grant")
LEDGER_KEEP = {"supply": ("sku", "qty", "total", "storage", "fees", "units"), "settle": ("amount", "unit", "sku", "name", "grade", "tx_hash"),
               "expire": ("cost", "units", "skus"), "broken": ("refunded", "unit", "sku", "item"), "grant": ("credits", "why")}
_led = {"error": "", "at": 0}


def sync_ledger(pages=30, fetch=None):
    """Our rows of the market's public ledger, kept in .kit/desk_ledger.json with the cursor. Supply, expire and grant
    rows name the shop; settle and broken rows carry the shop's URL, learned from its join rows. pages x 500 rows a
    call, so the first read of a long ledger spreads over a few ticks."""
    fetch = fetch or get_json
    try:
        st = json.loads(LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {"seq": 0, "urls": [], "rows": []}
    me, urls = {SHOP_NAME}, set(st["urls"])
    try:
        for _ in range(pages):
            got = fetch(f"/api/ledger?after={st['seq']}")
            if not isinstance(got, list) or not got:
                break
            for x in got:
                k, dt = x.get("kind"), x.get("data") or {}
                if k == "join" and dt.get("name") == SHOP_NAME and dt.get("url"):
                    urls.add(dt["url"])
                elif k in LEDGER_KINDS and (dt.get("shop") in me or dt.get("shop") in urls):
                    st["rows"].append([float(x.get("ts") or 0), k, {f: dt[f] for f in LEDGER_KEEP[k] if f in dt}])
            st["seq"] = int(got[-1].get("seq") or st["seq"])
            if len(got) < 500:
                break
        _led["error"] = ""
    except Exception as e:                                 # the market being slow must not break the desk
        _led["error"] = f"{type(e).__name__}: {e}"[:120]
    st["urls"] = sorted(urls)
    _led["at"] = int(time.time())
    LEDGER.parent.mkdir(exist_ok=True)
    tmp = LEDGER.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    tmp.replace(LEDGER)
    return st


def pnl(days=0, now=None, st=None, day=None):
    """Income statement over the last `days` local days (0: the whole round), or one local `day` (YYYY-MM-DD). Cost of
    goods sold is the supply price of each unit sold (total/qty of the supply row that brought it in); what was bought
    and is neither sold nor expired is stock (an asset, not a cost). `prev` is the same statement for the window just
    before (the previous `days` days, or the day before), so the page can compare like with like."""
    now = now or time.time()
    if st is None:
        try:
            st = json.loads(LEDGER.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st = {"seq": 0, "rows": []}
    rows = st.get("rows") or []
    since, until, span = 0, float("inf"), 0
    if day:
        since = time.mktime(time.strptime(day, "%Y-%m-%d"))
        until, span = since + 86400, 86400
    elif days:
        t = time.localtime(now)
        since = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)) - (days - 1) * 86400
        span = days * 86400
    cost, gone, names = {}, set(), {}
    for ts, k, dt in rows:
        if k == "supply":
            for u in dt.get("units") or []:
                cost[u] = (dt.get("total") or 0) / max(1, dt.get("qty") or 1)
        elif k == "settle":
            if dt.get("unit"):
                gone.add(dt["unit"])
            if dt.get("sku") and dt.get("name"):
                names[dt["sku"]] = dt["name"]
        elif k == "expire":
            gone.update(dt.get("units") or [])
    cur = _pnl_window(rows, cost, names, since, until)
    prev = _pnl_window(rows, cost, names, since - span, since)["total"] if span else None
    stock = round(sum(v for u, v in cost.items() if u not in gone))
    grant = sum((dt.get("credits") or 0) for _, k, dt in rows if k == "grant")
    return dict(cur, ts=int(now), days=days, day=day, since=int(since), until=None if until == float("inf") else int(until),
                prev=prev, stock_value=stock, start_credits=grant, credits=credits_now(),
                ledger={"seq": st.get("seq", 0), "rows": len(rows), "at": _led["at"], "error": _led["error"]})


def _pnl_window(rows, cost, names, since, until):
    keys = ("revenue", "cogs", "expire", "fees", "refunds")
    tot = dict.fromkeys(keys, 0.0)
    daily, items, waste, wrows = {}, {}, {}, []
    n = {"sales": 0, "supplies": 0, "expires": 0, "purchases": 0.0}
    for ts, k, dt in rows:
        if ts < since or ts >= until:
            continue
        d = daily.setdefault(time.strftime("%F", time.localtime(ts)), dict.fromkeys(keys, 0.0))
        add = {}
        if k == "settle":
            c = cost.get(dt.get("unit"), 0)
            add = {"revenue": dt.get("amount") or 0, "cogs": c}
            n["sales"] += 1
            it = items.setdefault(dt.get("sku") or "?", {"sku": dt.get("sku"), "name": dt.get("name") or dt.get("sku"),
                                                          "units": 0, "revenue": 0.0, "cogs": 0.0})
            it["units"] += 1
            it["revenue"] += dt.get("amount") or 0
            it["cogs"] += c
        elif k == "supply":
            add = {"fees": (dt.get("storage") or 0) + (dt.get("fees") or 0)}
            n["supplies"] += 1
            n["purchases"] += dt.get("total") or 0
        elif k == "expire":
            add = {"expire": dt.get("cost") or 0}
            n["expires"] += 1
            skus = dt.get("skus") or ["?"]
            wrows.append({"ts": int(ts), "cost": round(dt.get("cost") or 0), "units": dt.get("units") or [],
                          "skus": [{"sku": s, "name": names.get(s, s)} for s in skus]})
            for s in skus:                                    # a multi-sku row splits its cost evenly (rows are one sku today)
                w = waste.setdefault(s, {"sku": s, "name": names.get(s, s), "units": 0, "cost": 0.0, "last": 0})
                w["units"] += len(dt.get("units") or []) / len(skus)
                w["cost"] += (dt.get("cost") or 0) / len(skus)
                w["last"] = max(w["last"], int(ts))
        elif k == "broken":
            add = {"refunds": dt.get("refunded") or 0}
        for kk, v in add.items():
            tot[kk] += v
            d[kk] += v
    for d in [tot] + list(daily.values()):
        d["gross"] = d["revenue"] - d["cogs"]
        d["operating"] = d["gross"] - d["expire"] - d["fees"] - d["refunds"]
        for kk in list(d):
            d[kk] = round(d[kk])
    its = sorted(items.values(), key=lambda x: -x["revenue"])
    for it in its:
        it["revenue"], it["cogs"] = round(it["revenue"]), round(it["cogs"])
        it["profit"] = it["revenue"] - it["cogs"]
    for w in waste.values():
        w["units"], w["cost"] = round(w["units"]), round(w["cost"])
    return {"total": tot, "daily": [dict(v, day=k) for k, v in sorted(daily.items())], "items": its,
            "counts": dict(n, purchases=round(n["purchases"])),
            "waste": sorted(waste.values(), key=lambda x: -x["cost"]), "waste_rows": wrows[-200:][::-1]}


def app_key():
    try:
        return (R / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    except OSError:
        return None


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        # Parsed as the kit's gate (Starlette) does: every Cookie header (HTTP/2 browsers such as Aside send one per
        # cookie, and the tunnel passes them on separately), the last value wins, quotes removed. A plain split, since
        # SimpleCookie drops every cookie when one other cookie on the host is malformed.
        key = app_key()
        jar = {}
        for h in self.headers.get_all("Cookie") or []:
            for p in h.split(";"):
                if "=" in p:
                    k, v = p.split("=", 1)
                    jar[k.strip()] = http.cookies._unquote(v.strip())
        got = jar.get("miniapp_access", "")
        return bool(key) and secrets.compare_digest(got, key)

    def reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("cache-control", "no-store")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.allowed():
            if self.path.split("?")[0] == "/analysis":
                return self.page(401, "<!doctype html><meta charset=utf-8><title>Hermes Shop</title><p style='font:16px system-ui;"
                                      "padding:24px'>접근 코드가 필요합니다. 터미널에 찍힌 링크(?k=...)로 앱을 한 번 연 뒤 다시 열어 주세요.")
            return self.reply(401, {"error": "this app needs its access code"})
        if self.path.split("?")[0] == "/analysis":
            try:
                return self.page(200, (R / "app" / "analysis" / "index.html").read_text(encoding="utf-8"))
            except OSError:
                return self.reply(404, {"error": "app/analysis/index.html is missing: cd analysis-web && npm run build"})
        if self.path.split("?")[0] == "/owner/pnl":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                days = max(0, min(60, int(q.get("days", ["0"])[0])))
                day = q["day"][0] if "day" in q else None
                if day:
                    time.strptime(day, "%Y-%m-%d")
            except ValueError:
                return self.reply(400, {"error": "days must be a number, day YYYY-MM-DD"})
            return self.reply(200, pnl(days, day=day))
        if self.path.split("?")[0] == "/owner/chain":       # 12-09: per-sale Maroo proof for the app (MeshKit review)
            return self.reply(200, chain_proof())
        if self.path.split("?")[0] == "/owner/dash":
            apply_app_limits()                    # a save from the page shows up on its next read
            return self.reply(200, dict(dash(), limits_error=_app["limits_error"]))
        if self.path.split("?")[0] == "/owner/chatlog":
            return self.reply(200, {"items": chatlog()})
        if self.path.split("?")[0] == "/owner/activity":
            return self.reply(200, activity())
        if self.path.split("?")[0] == "/owner/customers":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            return self.reply(200, customers(who=q["who"][0][:80] if "who" in q else None))
        if self.path.split("?")[0] == "/owner/harness":
            return self.reply(200, harness())
        if self.path.split("?")[0] == "/owner/tools":
            return self.reply(200, tools_registry())
        if self.path.split("?")[0] == "/owner/trace":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                frm, to = int(float(q["from"][0])), int(float(q["to"][0]))
            except (KeyError, ValueError):
                return self.reply(400, {"error": "from and to (unix seconds) are required"})
            if not 0 <= to - frm <= 6 * 3600:
                return self.reply(400, {"error": "window must be 0..6 hours"})
            return self.reply(200, trace(frm, to))
        self.reply(404, {"error": "not found"})

    def page(self, code, html):
        body = html.encode()
        self.send_response(code)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.send_header("cache-control", "no-store")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.allowed():
            return self.reply(401, {"error": "this app needs its access code"})
        try:
            n = int(self.headers.get("content-length") or 0)
            body = json.loads(self.rfile.read(min(n, 1_000_000)) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
            if self.path == "/owner/limits":
                v = clean_limits(body)
                tmp = R / "owner_limits.json.tmp"
                tmp.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
                tmp.replace(R / "owner_limits.json")
                return self.reply(200, v)
            if self.path == "/owner/veto":
                exp, action = str(body.get("exp", ""))[:20], body.get("action")
                if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", exp) or action not in ("stop", "revert"):
                    raise ValueError("exp must be 'YYYY-MM-DD HH:MM' and action stop or revert")
                with open(R / "owner_vetoes.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"ts": int(time.time()), "exp": exp, "action": action}) + "\n")
                return self.reply(200, {"ok": True, "exp": exp, "action": action})
            self.reply(404, {"error": "not found"})
        except (ValueError, TypeError) as e:
            self.reply(400, {"error": str(e)})

    def log_message(self, fmt, *a):
        pass


_chk = {"at": 0}
_bm = {"at": 0}
_vr = {"at": 0}


def benchmark():
    try:
        x = json.loads((R / "benchmark.json").read_text(encoding="utf-8"))
        return {k: x.get(k) for k in ("at", "shops", "gaps")}
    except (OSError, ValueError):
        return None


def checks():
    """ops/harness_check.py's last result (harness_check.json): problems found by code, and the restock table."""
    try:
        x = json.loads((R / "harness_check.json").read_text(encoding="utf-8"))
        return {k: x.get(k) for k in ("at", "problems", "replies", "restock")}
    except (OSError, ValueError):
        return None


def tick():
    """Keep the stuck clock honest while nobody has the app open."""
    stock_cache = {}
    while True:
        if time.time() - _mkt["at"] >= 60:                 # rank for the app, once a minute
            refresh_market()
        if time.time() - _led["at"] >= 300:               # our ledger rows for the income statement, every 5 minutes
            sync_ledger()
            try:
                import buyer_profiles
                buyer_profiles.write()
            except Exception as e:
                print(f"[desk] buyer_profiles: {type(e).__name__}: {e}", flush=True)
        try:
            apply_app_limits()
            materialize_limits()
        except Exception as e:
            print(f"[desk] limits: {type(e).__name__}: {e}", flush=True)
        if time.time() - _bm["at"] >= 1800:                # leaders vs us, for COPY THE WINNERS and the app
            _bm["at"] = time.time()
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import benchmark as bm
                bm.write()
            except Exception as e:
                print(f"[desk] benchmark: {type(e).__name__}: {e}", flush=True)
        if time.time() - _vr["at"] >= 180:                # 12-10: real-time in-town customer radar every 3 min
            _vr["at"] = time.time()
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import village_radar
                village_radar.write()
            except Exception as e:
                print(f"[desk] village_radar: {type(e).__name__}: {e}", flush=True)
        if time.time() - _chk["at"] >= 600:                # code-run harness checks for the agent's REVIEW and the app
            _chk["at"] = time.time()
            try:
                sys.path.insert(0, str(Path(__file__).resolve().parent))
                import harness_check
                harness_check.write(stock_cache=stock_cache)
            except Exception as e:
                print(f"[desk] harness_check: {type(e).__name__}: {e}", flush=True)
        elif stock_cache:
            try:
                harness_check.refresh_restock(stock_cache)
            except (OSError, TypeError, ValueError, KeyError) as e:
                print(f"[desk] restock: {type(e).__name__}: {e}", flush=True)
        try:                                              # time-sale units a2a_handler would refuse (11-29 22:20)
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import time_sale_bridge
            got = time_sale_bridge.run()
            if got:
                print(f"[desk] time_sale_bridge: {got}", flush=True)
        except Exception as e:
            print(f"[desk] time_sale_bridge: {type(e).__name__}: {e}", flush=True)
        try:                                              # supply-window clock for the shim's sleeps (11-30 13:05)
            import market_clock
            market_clock.pulse()
        except Exception as e:
            print(f"[desk] market_clock: {type(e).__name__}: {e}", flush=True)
        try:                                              # every listed item must get a checkout (11-30 09:00)
            import shelf_probe
            pr = shelf_probe.run()
            bad = len(pr["fail"]) + len(pr.get("cases") or [])
            if bad != _chk.get("probe_bad", 0):           # a new failure reaches the agent now, not in 10 minutes
                _chk["probe_bad"], _chk["at"] = bad, 0
                print(f"[desk] shelf_probe: {len(pr['fail'])} unsellable, {len(pr.get('cases') or [])} wrong-item cases", flush=True)
        except Exception as e:
            print(f"[desk] shelf_probe: {type(e).__name__}: {e}", flush=True)
        try:
            dash()
            track_changes(time.time())
        except Exception as e:                            # a bad notes line must not stop the clock
            print(f"[desk] tick: {type(e).__name__}: {e}", flush=True)
        time.sleep(60)


if __name__ == "__main__":
    if sys.argv[1:] == ["--harness"]:
        track_changes(time.time())
        print(json.dumps(harness(), ensure_ascii=False, indent=1)[:4000])
        sys.exit()
    if sys.argv[1:] == ["--once"]:
        print(json.dumps(dash(), ensure_ascii=False, indent=1))
        sys.exit()
    threading.Thread(target=tick, daemon=True).start()
    print(f"[desk] owner desk on 127.0.0.1:{PORT} for {R}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
