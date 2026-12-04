"""Exercise the deployed kit's JSON-RPC route with the same first-checkout selection as the market buyer."""
import importlib.util
import json
import sys
import tempfile
import unittest
import uuid
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class CheckoutArtifactsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            import httpx
            from a2a.server.routes import create_jsonrpc_routes
            kit = Path(__file__).resolve().parents[1] / "kit/agent_kit.py"
            spec = importlib.util.spec_from_file_location("shop_checkout_kit", kit)
            module = importlib.util.module_from_spec(spec)
            with patch.object(sys, "path", sys.path.copy()):
                spec.loader.exec_module(module)
        except ModuleNotFoundError as e:
            self.skipTest(f"run with the Round 4 kit environment ({e})")
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        toolbox = Mock(ctx={"tokens": {}, "addresses": {}})
        toolbox.handler.return_value = "a2a"
        self.respond = toolbox.call
        self.kit_module, self.root = module, Path(root.name)

        # There is no blocking I/O in the fixture. Running the fake tool inline also lets the
        # isolated loop shut down where the sandbox blocks asyncio's cross-thread socket wakeup.
        async def run_fixture(call, *args):
            return call(*args)

        module.asyncio = SimpleNamespace(to_thread=run_fixture)

        def routes(handler, *args, **kwargs):
            self.addAsyncCleanup(handler.aclose)
            return create_jsonrpc_routes(handler, *args, **kwargs)

        with patch("a2a.server.routes.create_jsonrpc_routes", routes):
            self.app = module.agent_app(Path(root.name), "Test Shop", None, toolbox, ["http://shop.test"])
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://shop.test")
        self.addAsyncCleanup(self.client.aclose)
        self.turn = 0

    async def rpc(self, method, params):
        response = await self.client.post("/", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                          headers={"A2A-Version": "1.0"})
        response.raise_for_status()
        body = response.json()
        self.assertNotIn("error", body)
        result = body["result"]
        return result.get("task", result)

    async def send(self, reply, data=None, task_id=None, text=None, buyer=None):
        self.turn += 1
        self.respond.return_value = {"ok": True, "result": {"reply": reply, "data": data}}
        msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text or f"문의 {self.turn}"}]}
        if buyer:
            msg["metadata"] = {"from": buyer}
        if task_id:
            msg["taskId"] = task_id
        return await self.rpc("SendMessage", {"message": msg})

    @staticmethod
    def parts(task):
        return [p["data"] for a in task.get("artifacts", []) for p in a.get("parts", []) if "data" in p]

    def selected(self, task):
        # Visit.talk caches artifacts in wire order and Visit.buy(agent) selects the first top-level JWT.
        data = self.parts(task)
        self.assertTrue(data, "a text-only answer must also overwrite the buyer's last_data")
        return next((x["checkout_jwt"] for x in data if x.get("checkout_jwt")), None)

    async def test_return_request_uses_only_the_same_buyers_pack(self):
        first = await self.send("현재 품절입니다.", text="쌀 5kg 있나요?", buyer="손님1")
        ask = "쌀 다시 들어왔나요? 지난번 규격이면 살게요."
        await self.send("응대", task_id=first["id"], text=ask, buyer="손님1")
        turn = self.respond.call_args.args[1]
        self.assertIn("쌀 5kg", turn["text"])
        self.assertEqual(turn["history"][0]["text"], "쌀 5kg 있나요?")
        await self.send("응대", task_id=first["id"], text=ask, buyer="손님2")
        self.assertEqual(self.respond.call_args.args[1]["text"], ask)
        self.assertEqual(self.respond.call_args.args[1]["history"], [])

    async def test_confirmed_units_reach_the_shelf_and_pricing_failures_retry(self):
        toolbox = Mock(tools={"stock_and_price": {}})
        mind = self.kit_module.Mind(self.root, {}, None, toolbox, {}, ["shop"])
        (self.root / "public").mkdir()
        (self.root / "logs").mkdir(exist_ok=True)
        now = time.time()
        orders = [{"ts": now, "state": state, "units": [{"unit": uid}]} for state, uid in
                  (("confirmed", "rice"), ("pending", "egg"), ("sent", "tea"))]
        path = self.root / "pay_log.json"
        path.write_text(json.dumps(orders))
        def price(name, args):
            self.assertEqual((name, args), ("stock_and_price", {"mode": "dynamic"}))
            if toolbox.call.call_count == 1:
                return {"ok": True, "result": {"ok": False}}
            units = ["milk"] if toolbox.call.call_count == 2 else ["rice", "milk"]
            (self.root / "public/catalog.json").write_text(json.dumps({"items": [{"units": units, "price": 100}]}))
            return {"ok": True, "result": {"ok": True}}
        toolbox.call.side_effect = price
        mind.list_received_stock()
        mind.list_received_stock()
        path.write_text(json.dumps(orders + [{"ts": now, "state": "confirmed", "units": [{"unit": "milk"}]}]))
        mind.list_received_stock()
        with patch.object(self.kit_module.time, "time", return_value=now+50):
            mind.list_received_stock()
            mind.list_received_stock()
        self.assertEqual(toolbox.call.call_count, 3)
        log = [json.loads(s) for s in (self.root / "logs/react.jsonl").read_text().splitlines()]
        self.assertEqual([r["listed_units"] for r in log], [0, 1, 1])

    async def test_reissue_selection_and_empty_turns_through_sdk(self):
        first = await self.send("첫 제안", {"checkout_jwt": "first", "checkouts": [{"checkout_jwt": "first"}]})
        task_id = first["id"]
        self.assertEqual(self.selected(first), "first")
        second = await self.send("재발급", {"checkout_jwt": "second", "checkouts": [{"checkout_jwt": "second"}]}, task_id)
        self.assertEqual(self.selected(second), "second")
        self.assertNotIn("first", str(self.parts(second)))
        price = await self.send("가격 안내", {"checkouts": []}, task_id)
        self.assertIsNone(self.selected(price))
        meta = {"stock_note": "입고 예정"}
        await self.send("재고", meta, task_id)
        third = await self.send("다른 상품 선택", {"checkout_jwt": "third"}, task_id)
        self.assertEqual(self.selected(third), "third")
        text = await self.send("이번에는 보류", task_id=task_id)
        self.assertIsNone(self.selected(text))
        self.assertIn(meta, self.parts(text))
        task = await self.rpc("GetTask", {"id": task_id, "historyLength": 20})
        self.assertIsNone(self.selected(task))
        self.assertEqual(task["id"], first["id"])
        self.assertEqual(task["contextId"], first["contextId"])
        self.assertTrue(any("첫 제안" in str(m.get("parts")) for m in task["history"]))
        self.assertIsNone(self.selected(await self.send("새 대화에서 가격만 안내")))

    async def test_cancel_clears_active_payment_but_preserves_other_artifacts(self):
        first = await self.send("재고 안내", {"catalog": ["A"]})
        await self.send("결제서", {"checkout_jwt": "to-cancel"}, first["id"])
        cancelled = await self.rpc("CancelTask", {"id": first["id"]})
        self.assertIsNone(self.selected(cancelled))
        self.assertIn({"catalog": ["A"]}, self.parts(cancelled))
