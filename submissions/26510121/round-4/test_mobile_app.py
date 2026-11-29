"""Mobile access and alerts, with no live sales or push recipients."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
import httpx
from requests import Response
from starlette.testclient import TestClient

from mobile_app import create_app, encode, valid_subscription
from mobile_events import checkout_events, monitor_cycle, payment_events, read_json


ORIGIN = "https://shop.example"
ENDPOINT = "https://web.push.apple.com/demo"


def push_for(endpoint):
    key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"endpoint": endpoint, "keys": {"p256dh": encode(key), "auth": encode(b"a" * 16)}}


class MobileTests(unittest.TestCase):
    def test_pairing_and_exact_origin_gate_live_miniapp_routes(self):
        def respond(request):
            if request.url.path == "/":
                return httpx.Response(200, text="<body>operator</body>")
            return httpx.Response(200, json={"path": request.url.path, "token": request.headers.get("x-page-token")})

        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            transport = httpx.MockTransport(respond)
            with TestClient(create_app(private, ORIGIN, watch=False, upstream_transport=transport),
                            base_url=ORIGIN) as client:
                self.assertIn("/mobile/pair", client.get("/").text)
                self.assertEqual(client.get("/api/state").status_code, 401)
                self.assertEqual(client.get("/miniapp.js").status_code, 401)
                self.assertEqual(client.get("/mobile-sw.js").status_code, 401)
                self.assertEqual(client.get("/manifest.webmanifest").json()["display"], "standalone")
                code = read_json(private / "pairing.json")["code"]
                self.assertEqual(client.post("/mobile/pair", data={"code": code}).status_code, 403)
                response = client.post("/mobile/pair", data={"code": code}, headers={"Origin": ORIGIN})
                self.assertIn("/mobile-notifications.js", response.text)
                cookie = response.history[0].headers["set-cookie"].lower()
                self.assertIn("secure", cookie)
                self.assertIn("httponly", cookie)
                self.assertIn("samesite=strict", cookie)
                self.assertEqual(client.get("/api/state").status_code, 200)
                self.assertEqual(client.get("/mobile-sw.js").status_code, 200)
                self.assertEqual(client.post("/api/chat", json={}).status_code, 403)
                self.assertEqual(client.post("/api/chat", json={}, headers={
                    "Origin": ORIGIN, "X-Page-Token": "demo"}).json()["token"], "demo")
                self.assertEqual(client.get("/api/wallet").status_code, 404)

    def test_apple_subscription_filter_and_actual_encrypted_push_format(self):
        for bad in ("http://web.push.apple.com/demo", "https://web.push.apple.com.test/demo",
                    "https://shop.example/demo", "https://web.push.apple.com:444/demo",
                    "https://someone@web.push.apple.com/demo"):
            self.assertIsNone(valid_subscription(push_for(bad)))
        push = push_for(ENDPOINT)
        self.assertEqual(valid_subscription(push), push)
        response = Response()
        response.status_code = 201
        headers = {"Origin": ORIGIN}
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            with TestClient(create_app(private, ORIGIN, watch=False), base_url=ORIGIN) as client:
                client.post("/mobile/pair", data={"code": read_json(private / "pairing.json")["code"]}, headers=headers)
                self.assertEqual(client.post("/mobile/subscribe", json=push, headers=headers).status_code, 200)
                with patch("requests.Session.post", return_value=response) as outbound:
                    self.assertEqual(client.post("/mobile/test", headers=headers).json(), {"accepted": True})
                args, kwargs = outbound.call_args
                self.assertEqual(args[0], ENDPOINT)
                self.assertEqual(kwargs["headers"]["content-encoding"], "aes128gcm")
                self.assertIn("vapid", kwargs["headers"]["authorization"])
                self.assertNotIn("테스트 알림".encode(), kwargs["data"])

    def test_sale_delayed_and_released_are_distinct(self):
        claims = {"iat": 100, "item": "G-test", "price": 80}
        orders = {"a": ("pending", claims), "b": ("released", claims), "c": ("pending", claims)}
        rows = [
            {"round": 4, "kind": "wholesale", "seq": 1, "ts": 101, "data": {"shop": "seochanit"}},
            {"round": 3, "kind": "settle", "seq": 2, "ts": 101, "data": {"shop": "seochanit"}},
            {"round": 4, "kind": "settle", "seq": 3, "ts": 102, "data": {"shop": "other"}},
            {"round": 4, "kind": "settle", "seq": 4, "ts": 110, "data": {"checkout_hash": "a"}},
            {"round": 4, "kind": "settle", "seq": 5, "ts": 120, "data": {"shop": "seochanit", "sealed": True}},
        ]
        paid = {}
        self.assertEqual([event["id"] for event in payment_events(rows, orders, {"seochanit"}, paid)],
                         ["sale:4", "sale:5"])
        self.assertEqual([event["id"] for event in checkout_events(orders, paid, 100, 999)], ["released:b"])
        self.assertEqual([event["id"] for event in checkout_events(orders, paid, 100, 1000)],
                         ["released:b", "pending:c"])

    def test_monitor_persists_dedup_and_only_alerts_for_repeated_source_failure(self):
        subscriber = {"device": "phone", "since": 120}
        sent = []

        def send(_, event):
            sent.append(event["id"])
            return "accepted"

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "events.json"
            status = Path(temp) / "objective.json"
            status.write_text('{"alert":{"id":"objective-125","at":125,"rate":0.99}}', encoding="utf-8")
            with (patch("mobile_events.STATUS", status), patch("mobile_events.checkouts", return_value={}),
                  patch("mobile_events.ledger_events", side_effect=ValueError),
                  patch("mobile_events.local_app_health", return_value=True)):
                for now in (130, 160, 190, 220):
                    monitor_cycle(path, subscriber, send, now=now)
            self.assertEqual(sent, ["objective-125", "problem:ledger:190"])


if __name__ == "__main__":
    unittest.main()
