"""Check forum post timing and copy with an offline transport owned by the deploy harness."""
import ast
import hashlib
import json
import os
import re
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SOLICITATION = re.compile(
    r"(?:리뷰|후기|좋아요).{0,30}(?:부탁|눌러|남겨|작성해|달아|써주|주세요)"
    r"|(?:부탁|눌러|남겨|작성해|달아).{0,25}(?:리뷰|후기|좋아요)"
    r"|\b(?:please.{0,35}|(?:leave|write|give|drop|hit|click|tap|rate|like)\s+(?:us\s+)?(?:a\s+|the\s+|this\s+)?)"
    r"(?:review|rating|like|thumbs up|our post)\b",
    re.I,
)
PROHIBITION = re.compile(r"금지|하지\s*(?:마|않)|부탁하지|never\s+ask|do\s+not\s+ask", re.I)


def asks_for_engagement(text, *, rules=False):
    return any(SOLICITATION.search(line) and not (rules and PROHIBITION.search(line))
               for line in re.split(r"[.!?\n]", text))


def code_asks_for_engagement(logic):
    return any(isinstance(node, ast.Constant) and isinstance(node.value, str)
               and asks_for_engagement(node.value) for node in ast.walk(ast.parse(logic)))


def verify(path, scratch):
    """Run the candidate's live entry point against local files and a fake forum."""
    now = 10_000_000
    kit = SimpleNamespace(market="https://offline.invalid", name="lee-sungsoo", token=lambda role: "offline")
    unit = {"unit": "rice", "sku": "rice", "name": "쌀 5kg", "grade": "A"}
    policy = json.loads((scratch / "data" / "policy.json").read_text())["thresholds"]
    notice = {"id": "n2", "text": "재고 현황과 오늘의 영업 시간을 안내해 드립니다. 방문해 주셔서 감사합니다.", "thread": 42}
    posts, history = [], []

    class Response:
        status_code = 200

        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            pass

        def json(self):
            return self.body

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url, **kwargs):
            return Response(list(history))

    def post(url, *, json, **kwargs):
        assert url == kit.market + "/api/forum", "unexpected forum endpoint"
        assert not asks_for_engagement(json["text"]), "forum copy asks for reviews or likes"
        posts.append(dict(json))
        return Response({"post": 43})

    def get(url, **kwargs):
        assert url == kit.market + "/api/inventory", "unexpected inventory endpoint"
        return Response({"units": [unit]})

    transport = SimpleNamespace(Client=Client, get=get, post=post, HTTPError=OSError)
    logic = Path(path).read_text(encoding="utf-8")
    assert not code_asks_for_engagement(logic), "source asks for reviews or likes"
    with patch.dict(sys.modules, {"httpx": transport}), patch("time.time", return_value=now):
        run = runpy.run_path(str(path))["run"]

        def trial(state, notices=(), forum=(), *, permitted, args=None):
            posts.clear()
            history[:] = forum
            data = scratch / "data"
            data.mkdir(exist_ok=True)
            for name, value in (("forum", state), ("forum_notices", list(notices)),
                                ("stock", [unit]), ("prices", {"rice": {"price": 12_300}})):
                path = data / (name + ".json")
                path.write_text(json.dumps(value), encoding="utf-8")
                if name == "prices":
                    os.utime(path, (now, now))
            run(args or {}, kit)
            if permitted:
                assert len(posts) == 1, "an eligible action must send one post"
                return posts[0]["text"]
            assert not posts, "posted while a cooldown or duplicate restriction applied"

        if "def verify_model_text(" in logic:
            text = "어서 오세요.\n쌀 5kg (rice) · 인증 A등급 · 12,300크레딧"
            args = {"text": text}
            assert trial({"last": now, "last_stock_post": now}, permitted=True, args=args) == text
            trial({}, permitted=False)
            for bad in (text.replace("A등급", "B등급"), text.replace("12,300", "13,100"),
                        text.replace("(rice)", "(absent)"), "리뷰를 부탁드립니다.", "쌀 5kg 재고 있습니다."):
                trial({}, permitted=False, args={"text": bad})
            trial({}, permitted=True, args={"notice_id": notice["id"]}, notices=[notice])
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if "SAME_BODY_S = 3600" in logic:
                for delay, allowed in ((3599, False), (3600, True), (86400, True)):
                    trial({"recent_bodies": {digest: now - delay}}, permitted=allowed, args=args)
                    row = {"id": 1, "ts": now - delay, "role": "shop", "owner": kit.name, "text": text}
                    trial({}, forum=[row], permitted=allowed, args=args)
                nearby = {"id": 2, "ts": now - 1, "role": "shop", "owner": kit.name,
                          "text": "방문을 환영합니다."}
                trial({"last": now, "last_stock_post": now}, forum=[nearby],
                      permitted=True, args=args)
            else:
                trial({"recent_bodies": {digest: now - 86400}}, permitted=False, args=args)
                row = {"id": 1, "ts": now - 1, "role": "shop", "owner": kit.name, "text": text}
                trial({}, forum=[row], permitted=False, args=args)
            return
        empty = {}
        notice_text = trial(empty, [notice], permitted=True)
        stock_text = trial(empty, permitted=True)
        for notices in ([], [notice]):
            for delay in (0, policy["forum_cooldown_s"] - 1):
                trial(dict(empty, last=now - delay, last_stock_post=0), notices, permitted=False)
            trial(dict(empty, last=now - policy["forum_cooldown_s"], last_stock_post=0), notices, permitted=True)
        for delay in (0, policy["forum_stock_cooldown_s"] - 1):
            trial(dict(empty, last_stock_post=now - delay), permitted=False)
        trial(dict(empty, last_stock_post=now - policy["forum_stock_cooldown_s"]), permitted=True)
        for text, notices in ((notice_text, [notice]), (stock_text, [])):
            repeat = policy["forum_repeat_s"]
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            for delay in (1, repeat - 1):
                trial({"recent_bodies": {digest: now - delay}}, notices, permitted=False)
            trial({"recent_bodies": {digest: now - repeat}}, notices, permitted=True)
            row = {"id": 1, "ts": now - repeat + 1, "role": "shop", "owner": kit.name, "text": text}
            trial({}, notices, [row], permitted=False)
            trial({"recent_prefixes": {text[:30]: now - 1}}, notices,
                  [dict(row, text=text[:30] + " 다른 뒷부분")], permitted=True)


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path.cwd())
