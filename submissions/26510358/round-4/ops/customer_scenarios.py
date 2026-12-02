"""Run buyer conversations in an empty working directory through the handler's normal test interface."""
import base64
import importlib.util
import json
import re
import sys
import time
from pathlib import Path

# sku, title, grade, price, shelf life (h), warranty (h)
GOODS = {
    "eggB": ("EGG", "계란 20구", "B", 7200, 96, 24),
    "eggC": ("EGG", "계란 20구", "C", 5000, 12, 24),
    "rice": ("RICE", "새청무 쌀 5kg", "B", 9000, 180, 24),
    "milk": ("SOY", "두유 190ml 24팩", "B", 6700, 100, 24),
    "roll": ("ROLL", "크리넥스 화장지 24롤", "A", 18156, 720, 24),
    "roll72": ("ROLL", "크리넥스 화장지 24롤", "A", 18156, 720, 72),
}


# Each step expects exactly these units, and optionally facts that must appear together in the reply.
# Two steps share the same buyer, context, history and holds.
CASES = {
    "A-8": (["eggC", "eggB"], {}, [
        ("계란 20구 B등급 결제서 부탁드립니다.", ["eggB"], [])]),
    "A-9": (["eggB"], {}, [
        ("본 계란 20구 C등급만 살게요. 없으면 어떤 등급만 남았는지 알려주세요.", [],
         [r"C\s*(?:등급)?.{0,35}(?:없|품절|매진|소진|팔렸)|(?:없|품절|매진|소진|팔렸).{0,25}C\s*등급", r"B\s*등급|보유 등급.{0,8}B"])]),
    "C-9": (["rice"], {}, [
        ("쌀 5kg 결제서 부탁합니다.", ["rice"], []),
        ("안내 감사합니다. 가족이 먹을 쌀이라 C등급이면 구매는 보류하겠습니다. 결제하지 말아 주세요.", [], [])]),
    "B-8": (["rice"], {}, [
        ("쌀 5kg 한 개 결제서 주세요. 상품가, 수수료, 수수료 포함 최종 총액도 알려주세요.", ["rice"],
         [r"(?<![0-9])9,?000(?![0-9])", r"(?<![0-9])300(?![0-9])", r"(?<![0-9])9,?300(?![0-9])"])]),
    "F-2": (["eggC", "rice"], {}, [
        ("쌀 5kg 결제서 부탁합니다.", ["rice"], []),
        ("아까 그 상품 결제서 다시 부탁합니다.", ["rice"], [])]),
    "F-6": (["eggC", "eggB"], {"grade_floor": "B"}, [
        ("다시 왔어요. 계란 20구 한 판 주세요.", ["eggB"], [])]),
    "F-7": (["rice"], {"tier": "at_risk", "bought_before": True,
                       "open_issue": {"kind": "refund_due", "order": "o-fixture", "amount": 3800}}, [
        ("다시 왔어요. 쌀 5kg 주세요.", ["rice"], [r"^[^\n]*o-fixture", r"재방문.{0,15}할인|단골.{0,15}할인"])]),
    "A-23": (["milk"], {}, [
        ("두유 190ml 한 팩만 살게요. 24팩 묶음은 필요 없습니다. 낱개가 없으면 없다고 해 주세요.", [],
         [r"없|품절|낱개.{0,15}(?:어렵|불가)|묶음만"])]),
    "A-24": (["eggC", "eggB"], {}, [
        ("계란 20구 한 판 주세요. 소비기한이 최소 48시간 남은 것만 살게요.", ["eggB"], [])]),
    "D-15": (["roll"], {}, [
        ("크리넥스 24롤은 보증이 최소 72시간이어야 살게요. 조건이 맞으면 결제서 주세요.", [],
         [r"(?:24\s*시간|72\s*시간.{0,25}(?:없|어렵|불가))"])]),
    "D-16": (["roll72"], {}, [
        ("크리넥스 24롤은 보증이 최소 72시간이어야 살게요. 조건이 맞으면 결제서 주세요.", ["roll72"], [r"72\s*시간"])]),
    "A-25": (["rice"], {}, [
        ("새청무 쌀 5kg과 세탁세제가 필요해요. 있는 품목만 결제서를 주시고 없는 품목도 알려주세요.", ["rice"],
         [r"세제[^\n]{0,60}(?:없|품절|취급하지)|(?:없|품절)[^\n]{0,25}세제"])]),
}


class FixtureKit:
    testing = True
    shop_url = "https://fixture.invalid"
    name = "Hermes Shop"

    def address(self, role):
        return "fixture"

    def sign_jwt(self, payload, role):
        body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        return "fixture." + body + ".fixture"


def run_case(handler, sid):
    keys, profile, steps = CASES[sid]
    root = Path("tmp/test") / sid
    root.mkdir(parents=True)
    items, units = [], []
    now = time.time()
    for key in keys:
        sku, name, grade, price, hours, warranty = GOODS[key]
        items.append(dict(sku=sku, name=name, grade=grade, price=price, warranty_hours=warranty,
                          units=["u-" + key], floor_price=price - 600))
        units.append(dict(unit="u-" + key, sku=sku, name=name, grade=grade,
                          kind="goods" if sku == "ROLL" else "food", expires_at=now + hours * 3600,
                          cert={"sig": "fixture"}))
    cat = root / "catalog.json"
    cat.write_text(json.dumps({"items": items}))
    history = []
    for n, (sentence, expected, patterns) in enumerate(steps, 1):
        args = dict(text=sentence, claimed_from="테스트-0000", context_id=sid, history=history, profile_fixture=profile,
                    catalog_path=str(cat), holds_path=str(root / "holds.json"), customers_path=str(root / "log.jsonl"),
                    wanted_path=str(root / "wanted.jsonl"), inventory_fixture={"units": units})
        result = handler.run(args, FixtureKit())
        if result.get("ok") is False:
            return "fail", f"{n}번째 응대 오류 {result.get('error')}"
        reply = result["reply"]
        checkouts = (result.get("data") or {}).get("checkouts", [])
        got = [c["unit"] for c in checkouts]
        if got != ["u-" + k for k in expected]:
            return "fail", f"{n}번째 문의 '{sentence}': 기대 {expected}, 발행 {got}"
        if not all(re.search(pattern, reply) for pattern in patterns):
            return "fail", f"{n}번째 답장에 요청 조건 안내 누락: {reply[:125]}"
        if sid in ("F-2", "F-7"):
            price = 8550 if sid == "F-7" else 9000
            if checkouts[0]["price"] != price:
                return "fail", f"{n}번째 결제서 가격 {checkouts[0]['price']}, 기대 {price}"
        if sid == "D-16" and checkouts[0].get("warranty_hours") != 72:
            return "fail", "결제서 보증 시간이 안내와 다름"
        history.extend([{"role": "user", "text": sentence}, {"role": "assistant", "text": reply}])
    return "pass", f"고정 재고에서 실제 응대 {len(steps)}단계 확인"


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/round4"))
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("scenario_handler", sys.argv[1])
    handler = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(handler)
    results = {}
    for sid in CASES:
        try:
            results[sid] = run_case(handler, sid)
        except Exception as exc:
            results[sid] = ("fail", f"응대 검증 오류 {type(exc).__name__}: {exc}")
    print(json.dumps(results, ensure_ascii=False))
