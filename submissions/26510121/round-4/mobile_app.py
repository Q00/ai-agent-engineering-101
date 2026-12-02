"""Authenticated phone access to the existing Round 4 operator miniapp."""

from argparse import ArgumentParser
import asyncio
from base64 import urlsafe_b64encode, urlsafe_b64decode
from collections import deque
from contextlib import asynccontextmanager, suppress
from hashlib import sha256
import hmac
import html
import json
import logging
from pathlib import Path
import re
import secrets
from threading import Lock
import time
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
import httpx
from pywebpush import WebPushException, webpush
import requests
from starlette.applications import Starlette
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route
import uvicorn

from mobile_events import RUNTIME, atomic_json, monitor_cycle, notice, read_json


PRIVATE = RUNTIME / "mobile"
ASSETS = RUNTIME.parent / "mobile"
COOKIE = "round4_operator"
UPSTREAM = "http://127.0.0.1:8800"
# The phone reads exactly what the desktop page reads. dashboard.json (and the live/overview scripts) were missing,
# so the iPhone app showed the new screens with no data; api/save and api/load carry approvals (kit v5.3).
READ = {"", "miniapp.js", "shop.js", "shop.css", "live.js", "objective-status.json", "dashboard.json", "strategy.json",
        "api/state", "api/load", "icon-192.png", "icon-512.png", "apple-touch-icon.png", "favicon.ico"}
ICONS = {"apple-touch-icon.png", "icon-192.png", "icon-512.png", "favicon.ico"}
WRITE = {"api/chat", "api/offer", "api/answer", "api/save"}
NO_CACHE = {"Cache-Control": "no-store", "Referrer-Policy": "same-origin", "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY"}


def encode(data):
    return urlsafe_b64encode(data).rstrip(b"=").decode()


def as_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.port not in (None, 443) or parsed.username or parsed.password
            or not parsed.hostname or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
        raise ValueError("expected an HTTPS origin")
    return f"https://{parsed.netloc.lower()}"


def pairing_page(private, origin, pairing_code):
    safe_origin, safe_code = html.escape(origin, quote=True), html.escape(pairing_code)
    (private / "pairing.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>아이폰 상점 연결</title>'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<main style="font: 18px system-ui;max-width:720px;margin:3rem auto;padding:1rem">'
        '<h1>아이폰 상점 연결</h1><p>아이폰 Safari에서 아래 주소를 열고 공유 → 홈 화면에 추가를 누르세요.</p>'
        f'<p><a href="{safe_origin}">{safe_origin}</a></p>'
        '<p>홈 화면의 상점 아이콘을 연 다음 아래 연결 코드를 입력하세요.</p>'
        f'<p><code style="user-select:all">{safe_code}</code></p>'
        '<p>미니앱에서 알림 켜기와 허용을 누르고 테스트 알림을 보내세요.</p></main>',
        encoding="utf-8"
    )


def valid_subscription(payload):
    try:
        endpoint = payload["endpoint"]
        keys = {name: payload["keys"][name] for name in ("p256dh", "auth")}
        if len(endpoint) > 2000:
            return None
        parsed = urlsplit(endpoint)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or not host.endswith(".push.apple.com") or parsed.port not in (443, None)
                or parsed.username is not None or parsed.password is not None or parsed.fragment or not parsed.path):
            return None
        if not all(re.fullmatch(r"[A-Za-z0-9_-]{1,90}", value) for value in keys.values()):
            return None
        public, auth = (urlsafe_b64decode(value + "=" * (-len(value) % 4)) for value in keys.values())
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public)
        if len(public) != 65 or len(auth) != 16:
            return None
    except (KeyError, AttributeError, ValueError, TypeError):
        return None
    return {"endpoint": endpoint, "keys": keys}


async def limited_body(request, limit=65536):
    body = bytearray()
    async for piece in request.stream():
        body.extend(piece)
        if len(body) > limit:
            raise ValueError("request too large")
    return bytes(body)


def create_app(private, origin, *, watch=True, upstream_transport=None):
    private.mkdir(parents=True, exist_ok=True)
    credentials_path = private / "pairing.json"
    credentials = read_json(credentials_path)
    if not credentials:
        credentials = {"code": secrets.token_urlsafe(18), "cookie": secrets.token_urlsafe(32)}
        atomic_json(credentials_path, credentials)
    key_path = private / "vapid.pem"
    if not key_path.is_file():
        key_path.write_bytes(ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    vapid_key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    public_key = encode(vapid_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    pairing_page(private, origin, credentials["code"])
    subscription_path = private / "subscription.json"
    subscription_lock = Lock()
    pair_attempts = deque()
    last_test = 0.0

    def subscription():
        with subscription_lock:
            saved = read_json(subscription_path)
            return saved if saved.get("origin") == origin else None

    def send(subscriber, event):
        try:
            with requests.Session() as session:
                session.max_redirects = 0
                webpush(subscription_info=subscriber["push"], data=json.dumps(event, ensure_ascii=False),
                        vapid_private_key=str(key_path), vapid_claims={"sub": origin},
                        ttl=21600, timeout=8, requests_session=session)
            return "accepted"
        except WebPushException as error:
            status = error.response.status_code if error.response is not None else 0
            logging.warning("Phone push response: %s", status)
            if status in {404, 410}:
                with subscription_lock:
                    if read_json(subscription_path).get("device") == subscriber["device"]:
                        atomic_json(subscription_path, {})
                return "expired"
            return "retry" if status == 0 or status == 429 or status >= 500 else "rejected"
        except requests.RequestException as error:
            logging.warning("Phone push transport: %s", type(error).__name__)
            return "retry"

    async def worker():
        while True:
            try:
                await asyncio.to_thread(monitor_cycle, private / "events.json", subscription(), send)
            except (OSError, ValueError, KeyError, TypeError) as error:
                logging.warning("Phone alert cycle delayed: %s", type(error).__name__)
            await asyncio.sleep(30)

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(base_url=UPSTREAM, timeout=30, trust_env=False,
                                    transport=upstream_transport) as client:
            app.state.upstream = client
            job = asyncio.create_task(worker()) if watch else None
            try:
                yield
            finally:
                if job:
                    job.cancel()
                    with suppress(asyncio.CancelledError):
                        await job

    def authorized(request):
        return hmac.compare_digest(request.cookies.get(COOKIE, "").encode(), credentials["cookie"].encode())

    def same_origin(request):
        return request.headers.get("origin") == origin

    async def pair(request):
        if not same_origin(request):
            return Response(status_code=403)
        now = time.monotonic()
        while pair_attempts and pair_attempts[0] < now - 60:
            pair_attempts.popleft()
        if len(pair_attempts) >= 12:
            return Response("잠시 후 다시 시도하세요.", status_code=429)
        try:
            body = (await limited_body(request, limit=1024)).decode()
            code = parse_qs(body, max_num_fields=4).get("code", [""])[0].strip()
        except ValueError:
            code = ""
        if not hmac.compare_digest(code.encode(), credentials["code"].encode()):
            pair_attempts.append(now)
            return HTMLResponse('연결 코드가 일치하지 않습니다. <a href="/">다시 시도</a>', status_code=403,
                                headers=NO_CACHE)
        response = RedirectResponse("/", status_code=303, headers=NO_CACHE)
        response.set_cookie(COOKIE, credentials["cookie"], secure=True, httponly=True, samesite="strict",
                            max_age=30 * 86400)
        return response

    async def mobile(request):
        if not authorized(request):
            return JSONResponse({}, status_code=401, headers=NO_CACHE)
        action = request.path_params["action"]
        if request.method == "GET":
            if action != "status":
                return Response(status_code=404)
            return JSONResponse({"publicKey": public_key, "subscribed": bool(subscription())}, headers=NO_CACHE)
        if not same_origin(request):
            return Response(status_code=403)
        if action == "subscribe":
            try:
                push = valid_subscription(json.loads(await limited_body(request, limit=4096)))
            except ValueError:
                push = None
            if not push:
                return JSONResponse({"error": "iPhone의 Apple 웹 푸시 주소를 확인할 수 없습니다."}, status_code=400)
            device = sha256(json.dumps(push, sort_keys=True).encode()).hexdigest()
            with subscription_lock:
                previous = read_json(subscription_path)
                if previous.get("device") != device or previous.get("origin") != origin:
                    atomic_json(subscription_path, {
                        "device": device, "origin": origin, "push": push, "since": time.time()
                    })
            return JSONResponse({"subscribed": True}, headers=NO_CACHE)
        if action == "test":
            nonlocal last_test
            subscriber = subscription()
            if not subscriber:
                return JSONResponse({"error": "이 기기에서 알림 켜기를 먼저 누르세요."}, status_code=409)
            if time.monotonic() - last_test < 10:
                return JSONResponse({"error": "10초 후 다시 시도하세요."}, status_code=429)
            last_test = time.monotonic()
            now = time.time()
            result = await asyncio.to_thread(send, subscriber, notice(
                f"test:{int(now)}", now, "seochanit · 테스트 알림", "아이폰 상점 알림이 연결되었습니다."))
            if result == "accepted":
                return JSONResponse({"accepted": True}, headers=NO_CACHE)
            return JSONResponse({"error": "Apple 웹 푸시에 전달하지 못했습니다. 알림 연결을 확인하세요."},
                                status_code=502, headers=NO_CACHE)
        return Response(status_code=404)

    async def proxy(request):
        path = request.path_params.get("path", "")
        is_post = request.method == "POST"
        if path not in (WRITE if is_post else READ):
            return Response(status_code=404)
        if path not in ICONS and not authorized(request):
            if path == "":
                return FileResponse(ASSETS / "pair.html", headers=NO_CACHE)
            return Response(status_code=401, headers=NO_CACHE)
        if is_post and not same_origin(request):
            return Response(status_code=403)
        headers = {key: request.headers[key] for key in ("content-type", "x-page-token") if key in request.headers}
        try:
            content = await limited_body(request) if is_post else None
            query = ("?" + request.url.query) if path == "api/load" and request.url.query else ""
            upstream = await request.app.state.upstream.request(request.method, "/" + path + query, headers=headers,
                                                               content=content)
        except ValueError:
            return Response(status_code=413)
        except httpx.HTTPError:
            return Response("상점 미니앱에 연결할 수 없습니다.", status_code=503, headers=NO_CACHE)
        response_headers = {**NO_CACHE, "Content-Type": upstream.headers.get("content-type", "application/octet-stream")}
        if not path and upstream.status_code == 200:
            page = upstream.content.replace(b"</body>", b'<script src="/mobile-notifications.js" defer></script></body>')
            return Response(page, status_code=200, headers=response_headers)
        return Response(upstream.content, status_code=upstream.status_code, headers=response_headers)

    def asset(filename, *, protected=False, media=None):
        async def serve(request):
            if protected and not authorized(request):
                return Response(status_code=401, headers=NO_CACHE)
            return FileResponse(ASSETS / filename, media_type=media, headers=NO_CACHE)
        return serve

    return Starlette(lifespan=lifespan, routes=[
        Route("/mobile/pair", pair, methods=["POST"]),
        Route("/mobile/{action}", mobile, methods=["GET", "POST"]),
        Route("/manifest.webmanifest", asset("manifest.webmanifest", media="application/manifest+json")),
        Route("/mobile-notifications.js", asset("notifications.js", protected=True, media="text/javascript")),
        Route("/mobile-sw.js", asset("sw.js", protected=True, media="text/javascript")),
        Route("/", proxy),
        Route("/{path:path}", proxy, methods=["GET", "POST"]),
    ])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True, type=as_origin)
    args = parser.parse_args()
    uvicorn.run(create_app(PRIVATE, args.origin), host="127.0.0.1", port=8801, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
