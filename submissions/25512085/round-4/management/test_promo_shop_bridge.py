import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from promo_shop_bridge import tick


class ShopBridgeTest(unittest.TestCase):
    def test_only_armed_exact_draft_and_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = {"name": "온종일마트", "market": "https://market.ourolabs.ai", "tokens": {"shop": "fixture"}}
            client = Mock()
            client.post.return_value = SimpleNamespace(status_code=200, json=lambda: {"post": 42})
            self.assertEqual(tick(tmp, ctx, client, now=1000)["state"], "idle")
            text = "☔ 우산은 접고 장바구니는 펴세요!\n계란 20구 — 1개\n주문 가능 수량과 가격을 확인해 드릴게요."
            body = {"text": text, "approved_at": 1000, "sha256": hashlib.sha256(text.encode()).hexdigest()}
            arm = Path(tmp) / "approved.json"
            arm.write_text(json.dumps({**body, "text": text + "!"}), encoding="utf-8")
            self.assertEqual(tick(tmp, ctx, client, now=1000)["state"], "withheld")
            client.post.assert_not_called()
            arm.write_text(json.dumps(body), encoding="utf-8")
            self.assertEqual(tick(tmp, ctx, client, now=1000), {"state": "posted", "post_id": 42})
            self.assertEqual(tick(tmp, ctx, client, now=1001)["state"], "duplicate")
            client.post.assert_called_once()
            self.assertEqual(client.post.call_args.kwargs["json"], {"text": text})
