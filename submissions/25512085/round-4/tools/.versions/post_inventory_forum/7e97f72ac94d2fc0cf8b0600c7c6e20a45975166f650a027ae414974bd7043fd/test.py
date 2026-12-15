import logic

class Resp:
    def __init__(self, code, body, headers=None):
        self.status_code, self._body, self.headers = code, body, headers or {}
        self.content, self.text = b"x", ""
    @property
    def is_success(self): return 200 <= self.status_code < 300
    def json(self): return self._body
class Kit:
    market = "https://market.ourolabs.ai"
    def token(self, role): return "token"
def test(run, kit):
    old = logic.httpx.post
    try:
        logic.httpx.post = lambda *a, **k: Resp(200, {"id":"p1"})
        assert run({"text":"마감특가", "thread":None}, Kit()) == {"ok":True, "result":{"id":"p1"}}
        logic.httpx.post = lambda *a, **k: Resp(429, {"retry_after":30})
        assert run({"text":"마감특가"}, Kit()) == {"ok":False, "rate_limited":True, "wait":30}
    finally:
        logic.httpx.post = old
