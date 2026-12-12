"""E-16. Replay synthetic supplies only, in a new process with no wallet or market."""
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
REQUEST, RELEASE = "tmp/hermes-pending-review-1212.json", "tmp/hermes-reviewed-buy-1212.json"
TS, SOY, RICE, MILK = 1797066365.399955, "G53c53244", "G00000123", "G00000456"
TO, TX = "0x" + "a" * 40, "0x" + "f" * 64
TEST_LOG = Path("tmp/test/pay_log.json")
PRIOR = "prior_supply_unresolved"


def _data(quote):
    return "0x" + hashlib.sha256(quote.encode()).hexdigest()


def _kst(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")


def _fixtures(age=1800, sku=RICE, name="쌀", cost=1000, hours=36):
    now = TS + age
    old = dict(ts=TS, credits=4208, to=TO, data_hex=_data("offline-old"), quote="offline-old",
               sku=SOY, qty=1, state="pending")
    digest = hashlib.sha256(json.dumps(old, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    row = dict(sku=sku, item=sku, name=name, held_now=0, target_held=1, staple=True, price_caps={"B": 1500},
               verdict="매입", estimated_order_qty=1, estimated_lot_margin=175, estimated_single_margin=175)
    files = {
        REQUEST: dict(row_sha256=digest, verified_at=int(TS) + 600, chain_id=450815, chain_through=25638495,
                      ledger_through=153236, soy_stock=0, no_matching_transfer=True, no_matching_supply=True),
        RELEASE: dict(row_sha256=digest, allowed_skus=[RICE, MILK]),
        "agent_limits.json": dict(set_at=_kst(now), max_pay_per_call=60000, max_pay_per_day=5000000),
        "owner_limits.json": dict(min_balance=3500000, max_pay_per_call=100000, max_pay_per_day=5000000,
                                  round_end_estimate=_kst(now + hours * 3600)),
        "harness_check.json": {"restock": [row]},
    }
    unit = dict(sku=sku, grade="B", cost=cost)
    pay = dict(to=TO, wei=(cost + 30) * 1000, data=_data("offline-new"))
    quote = dict(quote="offline-new", total=cost + 30, goods=cost, storage=30, pay=pay, units=[unit])
    fixtures = {"/api/chain": (200, dict(credit_wei=1000, network_fee_credits=100, market_fee_bps=100)),
                "/api/inventory": (200, dict(balance=3600000, units=[])),
                "quote": (402, quote), "confirm": (200, {"units": [dict(unit, unit="offline-unit")]})}
    return [old], dict(mode="buy", sku=sku, item=sku, qty=1, now=now, files=files, fixtures=fixtures)


class _Market(dict):
    """Count quote and confirmation requests, including attempts ending in an error."""
    def __init__(self, fixtures):
        super().__init__(fixtures)
        self.calls = []

    def __getitem__(self, key):
        self.calls.append(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        return self[key] if key in self else default


def _probe(run, logs, args, expected):
    TEST_LOG.write_text(json.dumps(logs))
    market = _Market(args["fixtures"])
    args["fixtures"] = market
    payments = []

    def pay(to, wei, data_hex, role):
        payments.append((to, wei, data_hex, role, json.loads(TEST_LOG.read_text())))
        if expected == "payment_uncertain":
            raise TimeoutError("synthetic uncertainty")
        return TX

    kit = SimpleNamespace(testing=True, pay=pay)
    new = dict(ts=args["now"], credits=1030, to=TO, data_hex=_data("offline-new"), state="pending",
               quote="offline-new", sku=args["sku"], qty=1)
    unit = dict(sku=args["sku"], grade="B", cost=1000, unit="offline-unit")
    result = run(args, kit)
    after = json.loads(TEST_LOG.read_text())
    journal = "unchanged" if after == logs else "changed"
    error = result.get("error")
    if expected in ("success", "payment_uncertain"):
        staged = logs + [new]
        paid = payments == [(TO, 1030000, new["data_hex"], "shop", staged)]
        if expected == "success":
            final = logs + [dict(new, state="confirmed", tx_hash=TX, units=[unit])]
            passed = (paid and after == final and result.get("ok") is True and result.get("tx_hash") == TX
                      and result.get("quote") == new["quote"] and result.get("credits") == 1030
                      and result.get("units") == [unit] and market.calls.count("confirm") == 1)
        else:
            # A second, distinct quote must stop before even requesting it.
            changed = dict.__getitem__(market, "quote")[1]
            changed["quote"] = "offline-third"
            changed["pay"]["data"] = _data("offline-third")
            again = run(args, kit)
            passed = (paid and result.get("ok") is False and error == expected and after == staged
                      and again.get("ok") is False and again.get("error") == PRIOR and len(payments) == 1
                      and json.loads(TEST_LOG.read_text()) == staged and "confirm" not in market.calls)
        passed = passed and market.calls.count("quote") == 1
        if passed:
            journal = "verified"
    else:
        passed = (result.get("ok") is False and bool(error) and not payments and after == logs
                  and "confirm" not in market.calls and (expected == "refuse" or error == expected))
        if expected in (PRIOR, "no_recorded_transfer"):
            passed = passed and "quote" not in market.calls
    # No free-form return values, quotes, recipient identifiers or source text cross this boundary.
    known = {PRIOR, "payment_uncertain", "no_recorded_transfer", "call_limit", "daily_limit", "operating_limit",
             "balance_floor", "lot_margin", "below_unit_floor", "final_12h_buy_disabled", "final_48h_cost_limit",
             "stale_operating_limits", "restock_verdict", "duplicate_quote", "duplicate_transfer"}
    return dict(passed=bool(passed), pay_calls=len(payments), journal=journal, quote_calls=market.calls.count("quote"),
                confirm_calls=market.calls.count("confirm"), error=error if error in known else "other" if error else None)


def _replay(run):
    cases = {}

    def check(key, expected=PRIOR, *, omit=(), old=None, another=None, release=None, review=None, change=None,
              arguments=None, target=None, payment=None, agent=None, owner=None, balance=None, **options):
        logs, args = _fixtures(**options)
        files, fixtures = args["files"], args["fixtures"]
        if old:
            logs[0].update(old)
        if another:
            logs.append(dict(logs[0], **another))
        if change == "removed":
            logs.clear()
        if change == "caller":
            args["release"] = files[RELEASE]
            files["other.json"] = files[RELEASE]
        if change == "legacy":
            logs.append(dict(ts=TS, credits=100, to=TO, data_hex="0x12", state="sent"))
        if change == "duplicate":
            logs.append(deepcopy(logs[0]))
        files[REQUEST].update(review or {})
        files[RELEASE].update(release or {})
        files["agent_limits.json"].update(agent or {})
        files["owner_limits.json"].update(owner or {})
        files["harness_check.json"]["restock"][0].update(target or {})
        for key_to_omit in omit:
            del files[key_to_omit]
        args.update(arguments or {})
        quote = fixtures["quote"][1]
        quote["pay"].update(payment or {})
        if change == "old_quote":
            quote["quote"] = logs[0]["quote"]
        if change == "wrong_unit":
            quote["units"][0]["sku"] = SOY
        if balance is not None:
            fixtures["/api/inventory"][1]["balance"] = balance
        cases[key] = _probe(run, logs, args, expected)

    check("ordinary", "success", change="removed", omit=(REQUEST, RELEASE))
    check("no_review", omit=(REQUEST, RELEASE))
    check("no_release", omit=(RELEASE,))
    check("release_in_args", omit=(RELEASE,), change="caller")
    check("no_request", omit=(REQUEST,))
    check("other_approval", release={"row_sha256": "b" * 64})
    check("wrong_hash", review={"row_sha256": "a" * 64})
    check("unverified", review={"no_matching_transfer": False})
    check("bad_sku_list", release={"allowed_skus": RICE})
    check("duplicate_sku", release={"allowed_skus": [RICE, RICE]})
    check("soy_in_list", release={"allowed_skus": [RICE, SOY]})
    check("unexpected_release_key", release={"extra": 1})
    check("duplicate_pending", change="duplicate")
    second = dict(ts=TS + 30, sku=MILK, quote="offline-other", data_hex=_data("offline-other"))
    check("two_pending", another=second)
    check("another_sent", another=dict(second, state="sent", tx_hash=TX))
    check("duplicate_history", another=dict(second, state="confirmed", tx_hash=TX, quote="offline-old"))
    check("duplicate_data", another=dict(second, state="confirmed", tx_hash=TX, data_hex=_data("offline-old")))
    check("removed", change="removed")
    check("sent", old=dict(state="sent", tx_hash=TX))
    check("confirmed", old=dict(state="confirmed", tx_hash=TX))
    check("mutated", old=dict(tx_hash=TX))
    check("wrong_amount", old=dict(credits=4207))
    check("changed_quote", old=dict(quote="offline-changed", data_hex=_data("offline-changed")))
    check("other_recipient", old=dict(to="0x" + "b" * 40))
    check("extra_key", old=dict(extra=True))
    check("old_confirm", "no_recorded_transfer", arguments=dict(mode="confirm", quote="offline-old"))
    check("transfer", "refuse", arguments=dict(mode="transfer", to=TO, credits=100, data_hex="0x12"))
    check("soy_sku", sku=SOY, name="쌀")
    check("soy_name", name="무가당 두유")
    check("alias", name="베지밀")
    check("soy_broth", name="콩국물")
    check("ambiguous", name="그린비아")
    check("unknown_sku", sku="G00000abc")
    check("old_quote", "refuse", change="old_quote")
    check("old_data", "refuse", payment=dict(data=_data("offline-old")))
    check("wrong_recipient", "refuse", payment=dict(to="0x" + "b" * 40))
    check("wrong_data", "refuse", payment=dict(data="0x12"))
    check("wrong_sku", "refuse", change="wrong_unit")
    check("changed_target", "restock_verdict", target=dict(target_held=0))
    check("call_cap", "call_limit", agent=dict(max_pay_per_call=1029))
    check("owner_cap", "call_limit", owner=dict(max_pay_per_call=1029))
    check("stale", "stale_operating_limits", agent=dict(set_at=_kst(TS - 10800)))
    check("final_12h", "final_12h_buy_disabled", hours=12)
    check("final_48h", "final_48h_cost_limit", hours=48, cost=20001)
    check("lot_margin", "lot_margin", cost=1250)
    check("unit_margin", "below_unit_floor", cost=1280)
    # 4,208 + 1,030 exactly once against daily spend. Also reserve the 100 network fee above 3,500,000.
    for suffix, age in (("", 1800), ("_expired", 86401)):
        check("eligible" + suffix, "success", age=age, agent=dict(max_pay_per_day=5238), balance=3505338)
        check("daily" + suffix, "daily_limit", age=age, owner=dict(max_pay_per_day=5237))
        check("floor" + suffix, "balance_floor", age=age, balance=3505337)
    check("legacy", "success", change="legacy", sku=MILK, name="흰우유")
    check("uncertain", "payment_uncertain")
    return cases


def check_source(source):
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as work:
        proc = subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve())], input=source, cwd=work,
                              env={"PATH": os.defpath}, capture_output=True, text=True, timeout=8, check=True)
        cases = json.loads(proc.stdout)
        if not isinstance(cases, dict) or not cases:
            raise ValueError("missing replay")
        return cases


def check_file(logic):
    return check_source(logic.read_text(encoding="utf-8"))


def _isolated():
    work = Path.cwd()
    if work.parent != ROOT / "tmp":
        raise RuntimeError("temporary working directory required")
    source = sys.stdin.read()
    sys.path.insert(0, str(ROOT / "kit"))
    from forge_runner import guard
    sys.path.pop(0)
    guard({"write": ["tmp/test"]}, work, signer=None)
    TEST_LOG.parent.mkdir(parents=True)
    # Also constrain os.open (used with flock by pay_guard), and reads outside the fixture directory.
    allowed = (work, Path(sys.base_prefix) / "lib", Path(sys.prefix) / "lib")

    def audit(event, args):
        if event == "open" and not isinstance(args[0], int):
            path = Path(os.fsdecode(args[0])).resolve()
            writing = args[2] & (os.O_RDWR | os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            roots = (work / "tmp/test",) if writing else allowed
            if not any(path.is_relative_to(root) for root in roots):
                raise PermissionError("outside replay")
        if event.startswith(("socket.", "subprocess.")) or event in (
                "os.system", "os.spawn", "os.exec", "os.chdir", "os.rename", "os.remove", "os.symlink", "os.link"):
            raise PermissionError("unavailable in replay")

    sys.addaudithook(audit)
    namespace = {"__name__": "logic", "__file__": "logic.py"}
    exec(compile(source, "logic.py", "exec"), namespace)
    print(json.dumps(_replay(namespace["run"])))


if __name__ == "__main__":
    _isolated()
