"""Optional owner-only view of MJ observations. Not a forge tool or a collector.

Attach to the existing miniapp Gate at construction time with
mount_preview(gate, observer_db, shop_root=shop_root). Nothing mounts or starts on import.
"""

import asyncio
from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
import json
import math
from pathlib import Path
import sqlite3
import time


FRESH_SECONDS = 300
SHOP = "온종일마트"
PAGE = "/mj-observation"
API = "/api/mj-observation"
OFFER = "/mj-observation-offer.js"
KST = timezone(timedelta(hours=9))


def _natural(n):
    return type(n) is int and n >= 0


def _sample(db, name, now):
    # The latest attempt wins: never substitute an earlier success after a failed read.
    row = db.execute("SELECT utc, payload, error FROM samples WHERE endpoint=? "
                     "ORDER BY id DESC LIMIT 1", (name,)).fetchone()
    if not row:
        return {"state": "missing"}, None
    stamp, raw, error = row
    if type(stamp) not in (float, int) or not math.isfinite(stamp) or not 0 <= stamp <= now:
        return {"state": "invalid_time"}, None
    info = {"observed_at": stamp, "state": "fresh"}
    if error is not None:
        return {**info, "state": "failed"}, None
    if now - stamp > FRESH_SECONDS:
        return {**info, "state": "stale"}, None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
    except (TypeError, ValueError, RecursionError):
        return {**info, "state": "invalid"}, None
    return info, data


def _shops(info, data):
    if data is None:
        return info
    if type(data.get("round")) is not int or data["round"] != 4:
        return {**info, "state": "unconfirmed_round"}
    if not isinstance(data.get("shops"), list):
        return {**info, "state": "invalid"}
    seen = set()
    reporting = 0
    own = None
    for row in data["shops"]:
        if not isinstance(row, dict):
            return {**info, "state": "invalid"}
        name, stock = row.get("name"), row.get("stock")
        if not isinstance(name, str) or not name.strip() or name in seen:
            return {**info, "state": "invalid"}
        seen.add(name)
        if stock is not None:
            if not isinstance(stock, dict) or not all(_natural(q) for q in stock.values()):
                return {**info, "state": "invalid"}
            reporting += 1
            if name == SHOP:
                own = {"skus": sum(q > 0 for q in stock.values()), "units": sum(stock.values())}
    return {**info, "listed": len(seen), "reporting": reporting, "own_public_stock": own}


def _settlements(db, info, data):
    if data is None:
        return info
    seq = data.get("through_seq")
    if not _natural(seq) or seq > 2**63 - 1 or type(data.get("current")) is not bool:
        return {**info, "state": "invalid"}
    if not data["current"]:
        return {**info, "state": "catching_up", "through_seq": seq}
    # A completed marker must refer to the same local ledger. Ignore later rows.
    if seq and not db.execute("SELECT 1 FROM ledger WHERE seq=?", (seq,)).fetchone():
        return {**info, "state": "invalid"}
    stamp = info["observed_at"]
    total, sealed = db.execute(
        "SELECT count(*), coalesce(sum(sealed),0) FROM ledger "
        "WHERE round=4 AND kind='settle' AND seq<=? AND utc>? AND utc<=?",
        (seq, stamp - 3600, stamp),
    ).fetchone()
    return {**info, "through_seq": seq, "market_settles_1h": total, "sealed_1h": sealed}


def observation(path, *, now=None):
    """Return aggregates only. The DB path and clock are not HTTP input."""
    now = time.time() if now is None else now
    result = {"as_of": int(now), "source": "MJ public observations", "round_filter": 4}
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro",
                                     uri=True, timeout=0.25)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")  # shops, completion marker and counts share a snapshot
            result["shops"] = _shops(*_sample(db, "shops", now))
            result["ledger"] = _settlements(db, *_sample(db, "ledger", now))
    except (sqlite3.Error, OSError, ValueError):
        return {**result, "database": "unavailable"}
    return {**result, "database": "read_only"}


STATES = {"fresh": "최근 5분 이내", "missing": "관측 없음", "stale": "5분 초과",
          "failed": "최근 수집 실패", "catching_up": "원장 동기화 중", "invalid": "자료 형식 오류",
          "invalid_time": "관측 시각 오류", "unconfirmed_round": "라운드 4 미확인"}


def _summary(section):
    stamp = section.get("observed_at")
    when = datetime.fromtimestamp(stamp, KST).strftime("%m-%d %H:%M:%S KST") if stamp is not None else ""
    return f"{STATES[section['state']]} {when}".strip()


def render(data):
    lines = ["공개 자료 조회 전용입니다. 판매 가능 재고나 사입 지시가 아닙니다."]
    if data["database"] != "read_only":
        lines.append("관찰 DB를 읽을 수 없습니다.")
    else:
        s, l = data["shops"], data["ledger"]
        lines.extend(["상점: " + _summary(s), "원장: " + _summary(l)])
        if s["state"] == "fresh":
            lines.append(f"재고 공개 {s['reporting']} / 목록 {s['listed']}곳")
            own = s["own_public_stock"]
            lines.append("자점 공개 재고: " + ("미확인" if own is None else
                         f"{own['skus']}종 · {own['units']}개"))
        if l["state"] == "fresh":
            lines.append(f"표본 직전 1시간 시장 전체 R4 정산 {l['market_settles_1h']}건 "
                         f"(봉인 {l['sealed_1h']}건 포함) · 원장 {l['through_seq']}번까지")
    return ('<!doctype html><html lang="ko"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>MJ 공개 관측</title><main><h1>MJ 공개 관측</h1>' +
            "".join("<p>" + escape(line) + "</p>" for line in lines) +
            '<p><a href="/mj-observation">다시 조회</a></p>'
            '<p>선택 사항: 공개 집계만 샵에이전트에 제공합니다. 집계가 모델에 전달될 수 있습니다. '
            '이 화면을 닫으면 조회 요청에 답하지 못합니다. 판매·결제 판단에는 쓰지 마세요.</p>'
            '<button type="button" id="mj-offer">에이전트에 조회 도구 제공</button>'
            '<p role="status" id="mj-result"></p></main><script src="/miniapp.js"></script>'
            '<script src="/mj-observation-offer.js"></script></html>')


def mount_preview(gate, observer_db, *, shop_root):
    """Opt-in only. Register the read-only view, data and script inside the Gate."""
    import miniapp
    from starlette.responses import HTMLResponse, JSONResponse, Response
    from starlette.routing import Route

    if not isinstance(gate, miniapp.Gate) or not gate.key:
        raise ValueError("The private miniapp Gate is required")
    routes = gate.inner.router.routes
    if any(getattr(r, "path", None) in (PAGE, API, OFFER) for r in routes):
        raise ValueError("MJ preview route already exists")
    # The DB must remain outside the app's static file tree; only aggregates travel to the page.
    path = Path(observer_db).resolve()
    if path.is_relative_to((Path(shop_root) / "app").resolve()):
        raise ValueError("Keep the observer DB outside app/")
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
               "Referrer-Policy": "no-referrer"}
    offer_script = Path(__file__).with_name("offer.js").read_text(encoding="utf-8")

    async def sdk(_req):
        return Response(offer_script, media_type="text/javascript", headers=headers)

    async def get(req):
        data = await asyncio.to_thread(observation, path)
        status = 200 if data["database"] == "read_only" else 503
        if req.url.path == API:
            return JSONResponse(data, status_code=status, headers=headers)
        return HTMLResponse(render(data), status_code=status, headers=headers)

    routes[:0] = [Route(PAGE, get, methods=["GET"]), Route(API, get, methods=["GET"]),
                  Route(OFFER, sdk, methods=["GET"])]
    return gate
