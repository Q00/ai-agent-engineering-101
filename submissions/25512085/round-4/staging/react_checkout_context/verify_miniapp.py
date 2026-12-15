"""Run the installed miniapp's POST route with in-memory A2A transport and fixture wallet."""
import asyncio
import json
import time
from unittest.mock import patch

import httpx
import miniapp
from verify import ITEM, SKU, verify


def run(kit_dir, project):
    loop = asyncio.new_event_loop()  # before the fixture denies all network sockets
    def check(root, tb, mind, kit, count):
        app = miniapp.app(root, mind, tb, kit.Event, name="fixture", a2a_port=1)
        client = httpx.AsyncClient
        inquiry = ITEM + " 재고 있나요?"
        purchase = ITEM + " B등급 한 통 3,248크레딧 결제서 부탁합니다."
        def fixture_a2a(req):
            assert req.url.host == "127.0.0.1" and req.url.port == 1
            body = json.loads(req.content)
            assert body["method"] == "message/send"
            msg = body["params"]["message"]
            text = msg["parts"][0]["text"]
            assert text in (inquiry, purchase)
            ev = kit.Event("a2a", "fixture", text, task=msg["messageId"])
            ev.claim = "fixture-customer"
            ev.reply_by = time.monotonic() + 60
            assert tb.run("sales_handler", "call", {"text": text}, handler_kind="a2a")["result"] == {"defer": True}
            mind.deliver(ev)
            args = {"to": ev.id, "text": "모의 재고 안내"}
            if text == purchase:
                issued = mind._sales_call("sales_handler", dict(task_id=ev.task, sku=SKU, grade="B",
                                         quantity=1, price=3248), mind.waiting_customers())
                args.update(text="모의 결제서", checkout_ref=issued["checkout_ref"])
            assert mind.reply(args) == "sent"
            answer = ev.answer
            result = {"status": {"state": answer["state"], "message": {"parts": [{"text": answer["reply"]}]}},
                      "artifacts": [{"parts": [{"data": answer["data"]}]}] if answer.get("data") else []}
            return httpx.Response(200, json={"result": result})
        async def queries():
            async with client(transport=httpx.ASGITransport(app=app), base_url="http://fixture.invalid") as browser:
                with patch.object(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(fixture_a2a), **kw)):
                    for text, expected in ((inquiry, False), (purchase, True)):
                        before = count()
                        response = await browser.post("/api/test-a2a", json={"text": text, "from": "fixture"})
                        data = response.json()
                        assert response.status_code == 200 and data["ok"] and data["has_checkout_jwt"] is expected
                        assert count() - before == int(expected)
                        if expected:
                            assert data["data"]["price"] == 3248 and data["data"]["grade"] == "B"
        loop.run_until_complete(queries())
        return {"miniapp_http": [200, 200], "miniapp_signatures": [0, 1], "miniapp_checkout_price": 3248}
    try:
        return verify(kit_dir, project, additional_check=check)
    finally:
        loop.close()
