"""Install Code Desk routes inside the *existing* miniapp Gate and router."""

import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import re
import secrets

from codedesk import CodeDesk, Full, ID, decode
from codedesk_forge import RecoveryRequired, Rejected, Stale


def wrap_app(miniapp, kit, desk_factory=CodeDesk):
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route

    original = miniapp.app
    upstream_run = kit.cmd_run
    tunnel_only = False
    headers = {"Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin",
               "X-Content-Type-Options": "nosniff"}

    def cmd_run(args):
        nonlocal tunnel_only
        # Trust the shared CLI's parsed settings, not a request-supplied proxy header alone.
        # The CLI keeps the origin listener on loopback so LAN clients cannot spoof Cloudflare.
        tunnel_only = bool(args.app_tunnel and args.app_host == "127.0.0.1")
        try:
            return upstream_run(args)
        finally:
            tunnel_only = False

    kit.cmd_run = cmd_run

    def reply(value, status=200):
        return JSONResponse(value, status_code=status, headers=headers)

    async def request_json(req):
        if req.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise Rejected("application/json is required")
        body = bytearray()
        async for chunk in req.stream():
            if len(body) + len(chunk) > 50000:
                raise Rejected("request body too large")
            body.extend(chunk)
        return decode(body)

    def app(root, mind, toolbox, Event, name="agent", key=None):
        web = original(root, mind, toolbox, Event, name=name, key=key)
        # Without the kit's real Gate, a local HTTP caller could fetch the SDK and both tokens.
        if not tunnel_only or not key or not isinstance(web, miniapp.Gate):
            return web
        page_token = web.state.page_token
        code_token = secrets.token_urlsafe(32)
        inner = web.inner
        try:
            desk = desk_factory(root, kit, toolbox, mind.model, page_secrets=(key, page_token, code_token))
        except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError):
            desk = None  # the ordinary miniapp remains available; do not log private job data
        template = Path(__file__).with_name("codedesk_sdk.js").read_text(encoding="utf-8")
        script = template.replace('"__PAGE_TOKEN__"', json.dumps(page_token)).replace(
            '"__CODE_TOKEN__"', json.dumps(code_token))

        def local(req):
            return req.headers.get("sec-fetch-site") in (None, "none", "same-origin")

        def https_tunnel(req):
            # Cloudflare quick tunnel, not arbitrary reverse proxies. Only the loopback
            # connector can reach this listener remotely; these headers are not standalone auth.
            host = req.headers.get("host", "").lower()
            if not re.fullmatch(r"[a-z0-9-]+\.trycloudflare\.com", host):
                return False
            if req.headers.get("x-forwarded-proto") != "https" or not req.headers.get("cf-ray"):
                return False
            try:
                return json.loads(req.headers.get("cf-visitor", "")) == {"scheme": "https"}
            except (ValueError, RecursionError):
                return False

        def authenticated(req):
            page = req.headers.get("x-page-token", "").encode("utf-8")
            code = req.headers.get("x-code-token", "").encode("utf-8")
            return (local(req) and secrets.compare_digest(page, page_token.encode("ascii"))
                    and secrets.compare_digest(code, code_token.encode("ascii")))

        async def sdk(req):
            if not https_tunnel(req) or not local(req):
                return reply({"error": "same-origin HTTPS tunnel required"}, 403)
            if desk is None:
                return reply({"error": "Code Desk storage unavailable"}, 503)
            return Response(script, media_type="text/javascript", headers=headers)

        async def api(req):
            if not https_tunnel(req) or not authenticated(req):
                return reply({"error": "only the authenticated Code Desk page can use this API"}, 403)
            if desk is None:
                return reply({"error": "Code Desk storage unavailable"}, 503)
            job_id = req.path_params.get("job_id")
            if job_id is not None and not ID.fullmatch(job_id):
                return reply({"error": "job not found"}, 404)
            try:
                if req.method in ("GET", "HEAD"):
                    if job_id is None:
                        return reply({"jobs": await asyncio.to_thread(desk.recent)})
                    return reply(await asyncio.to_thread(desk.detail, job_id))
                body = await request_json(req)
                if job_id is None:
                    return reply(await asyncio.to_thread(desk.submit, body), 202)
                if req.url.path.endswith("/decline"):
                    if body != {"declined": True} or body.get("declined") is not True:
                        raise Rejected("explicit decline is required")
                    return reply(await asyncio.to_thread(desk.decline, job_id))
                return reply(await asyncio.to_thread(desk.approve, job_id, body), 202)
            except KeyError:
                return reply({"error": "job not found"}, 404)
            except Full as exc:
                return reply({"error": str(exc)}, 429)
            except (Stale, RecoveryRequired) as exc:
                return reply({"error": str(exc)}, 409)
            except Rejected as exc:
                return reply({"error": str(exc)}, 400)
            except (ValueError, RecursionError, UnicodeError):
                return reply({"error": "invalid JSON or encoding"}, 400)
            except OSError:
                return reply({"error": "Code Desk storage unavailable"}, 503)

        inner.router.routes[:0] = [
            Route("/codedesk.js", sdk),
            Route("/api/code/jobs", api, methods=["GET", "POST"]),
            Route("/api/code/jobs/{job_id}", api),
            Route("/api/code/jobs/{job_id}/approve", api, methods=["POST"]),
            Route("/api/code/jobs/{job_id}/decline", api, methods=["POST"]),
        ]
        if desk is not None:
            lifespan = inner.router.lifespan_context

            @asynccontextmanager
            async def close_with_app(application):
                try:
                    async with lifespan(application) as state:
                        yield state
                finally:
                    await asyncio.to_thread(desk.close)

            inner.router.lifespan_context = close_with_app

        async def secure_owner_cookie(scope, receive, send):
            # Preserve the shared Gate and its cookie format; do not let this
            # owner cookie leak on a subsequent HTTP navigation to the tunnel.
            async def send_secure(message):
                if message["type"] == "http.response.start":
                    outgoing = []
                    issued = False
                    for field, value in message["headers"]:
                        if field.lower() == b"set-cookie" and value.startswith(miniapp.COOKIE.encode("ascii") + b"="):
                            value += b"; Secure"
                            issued = True
                        outgoing.append((field, value))
                    if issued:
                        outgoing.extend([(b"cache-control", b"no-store"), (b"referrer-policy", b"no-referrer")])
                    message = {**message, "headers": outgoing}
                await send(message)
            await web(scope, receive, send_secure)

        secure_owner_cookie.state = web.state
        return secure_owner_cookie

    return app
