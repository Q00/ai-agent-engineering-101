"""Translate the market's announced supply window into local timestamps for the desk and agent."""
import json
import tempfile
import time
import urllib.request
from pathlib import Path

R = Path(__file__).resolve().parent.parent
OUT = R / "ops" / "market_clock.json"
MARKET = "https://market.ourolabs.ai"



SERVER = {"skew": None}                   # our clock - the market server's clock, from its HTTP Date header


def _get(path):
    with urllib.request.urlopen(MARKET + path, timeout=10) as r:
        d = r.headers.get("Date")
        if d:
            from email.utils import parsedate_to_datetime
            SERVER["skew"] = time.time() - parsedate_to_datetime(d).timestamp()
        return json.loads(r.read())


def _load():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pulse(now=None):
    schedule = _get("/api/restock")
    observed = time.time() if now is None else now
    server_now, opens, closes = (schedule[key] for key in ("now", "opens_at", "closes_at"))
    if not all(type(t) is int for t in (server_now, opens, closes)) or closes <= max(server_now, opens):
        raise ValueError("invalid market restock window")
    skew = round(observed - server_now)
    start, end = opens + skew, closes + skew
    label = time.strftime("%H:%M:%S", time.localtime(start))
    out = {"at": int(observed), "period_s": 1200, "skew_s": skew,
           "opens_at_ts": start, "closes_at_ts": end, "open_now": start <= observed < end,
           "opened_at": label if start <= observed else "", "next_open_ts": start, "next_open": label}
    # The desk and the shim both refresh this file.
    with tempfile.NamedTemporaryFile(mode="w", dir=OUT.parent, delete=False, encoding="utf-8") as tmp:
        json.dump(out, tmp, ensure_ascii=False)
    Path(tmp.name).replace(OUT)
    return out


def bend(seconds, now=None, clock=None, forge_pending=False):
    """Wake for the published opening even when the snapshot was taken while closed."""
    now = time.time() if now is None else now
    c = clock if clock is not None else _load()
    if not c or now - c.get("at", 0) > 180:
        return seconds, ""
    if "opens_at_ts" in c:
        start, end = c["opens_at_ts"], c["closes_at_ts"]
        if start <= now < end and seconds > 20:
            return 20, "도매 공급창이 열렸습니다. 검증된 부족분을 먼저 확인하세요."
        if now < start and now + seconds > start:
            return max(1, int(start - now)), f"도매 개장 {c['next_open']}에 맞춰 기상"
        return seconds, ""
    # Older desk snapshots use an estimated wake zone.
    if c.get("open_now"):
        return (min(seconds, 20), "공급창이 지금 열려 있음 ({} 열림, 약 2.5분): 핵심 상품 pay_guard를 바로 할 것".format(
            c.get("opened_at", "?"))) if seconds > 20 else (seconds, "")
    z = c.get("zone")
    if not z:
        return seconds, ""
    if z[0] <= now <= z[1]:
        return (min(seconds, 45), f"공급창 예상 {c.get('next_open')} 전후: 45초마다 확인") if seconds > 45 else (seconds, "")
    if now < z[0] and now + seconds > z[0]:
        return max(10, int(z[0] - now)), f"공급창 예상 {c.get('next_open')}: 4분 30초 전에 깨움"
    if now < z[0] and seconds < 240 and not forge_pending:
        s = int(min(240, z[0] - now))
        if s > seconds:
            return s, f"다음 공급창 {c.get('next_open')}까지 시장 변화 없음: {s}초 잠 (포럼 5분 주기 유지)"
    return seconds, ""


if __name__ == "__main__":
    print(json.dumps(pulse(), ensure_ascii=False, indent=1))
