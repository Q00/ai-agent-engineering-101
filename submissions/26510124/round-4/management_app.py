"""Add operator routes INSIDE the official access-code Gate, never beside it."""
import asyncio
import json
import secrets
import threading
import time
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.routing import Route
from operations_view import snapshot


def attach(web, root, mind, *, preview=False, snapshot_fn=None):
    inner = getattr(web,'inner',web)
    nonce = secrets.token_urlsafe(32)
    cache = {}; lock = threading.Lock()

    def response(data,status=200):
        return JSONResponse(data,status_code=status,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    def collect():
        with lock:
            if time.monotonic()-cache.get('at',-1000)>8:
                cache['value'] = (snapshot_fn or snapshot)(root,mind)
                cache['at'] = time.monotonic()
            return cache['value']

    async def dashboard(request):
        try: return response(await asyncio.to_thread(collect))
        except Exception: return response({'error':'운영 상태를 읽지 못했습니다. 잠시 뒤 다시 확인해 주세요.'},503)

    async def session(request):
        return response({'nonce':nonce,'preview':preview,'enabled':getattr(mind,'debugger',None) is not None})

    async def jobs(request):
        debugger = getattr(mind,'debugger',None)
        if not debugger: return response({'error':'디버거가 활성화되지 않았습니다.'},503)
        if request.method=='GET': return response(debugger.view())
        # Access code remains the authentication boundary. This extra, same-origin nonce
        # prevents a cross-site form from turning the owner's cookie into repair authority.
        origin=request.headers.get('origin')
        if (not secrets.compare_digest(request.headers.get('x-admin-token',''),nonce)
                or request.headers.get('sec-fetch-site')=='cross-site'
                or (origin and (urlsplit(origin).scheme not in ('http','https') or urlsplit(origin).netloc!=request.headers.get('host')))
                or request.headers.get('content-type','').split(';')[0]!='application/json'):
            return response({'error':'관리자 페이지를 새로 열어 주세요.'},403)
        try:
            body=bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body)>16000: return response({'error':'요청이 너무 큽니다.'},413)
            data=json.loads(body)
            if not isinstance(data,dict): raise ValueError('잘못된 요청 형식')
            if not isinstance(data.get('conversation'),str): raise ValueError('대화 정보를 새로 불러와 주세요.')
            if request.url.path.endswith('/reset'):
                return response(debugger.reset_conversation(data['conversation']))
            result=debugger.submit(data.get('text'),data.get('mode'),data.get('request_id'),data['conversation'])
            return response(result,202)
        except (ValueError,TypeError) as error: return response({'error':str(error)},400)
        except RuntimeError as error: return response({'error':str(error)},409)

    inner.routes[0:0]=[Route('/api/operations',dashboard),Route('/api/admin/session',session),
                      Route('/api/admin/jobs',jobs,methods=['GET','POST']),
                      Route('/api/admin/conversation/reset',jobs,methods=['POST'])]
    return web


def install():
    import miniapp
    if getattr(miniapp.app,'operator_routes',False): return
    original=miniapp.app

    def wrapped(root,mind,toolbox,Event,name='agent',key=None):
        web=original(root,mind,toolbox,Event,name=name,key=key)
        # Production requires the upstream access-code gate. Local preview explicitly
        # attaches separately and never has market credentials.
        if key and getattr(mind,'debugger',None) is not None: attach(web,root,mind)
        return web
    wrapped.operator_routes=True
    miniapp.app=wrapped
