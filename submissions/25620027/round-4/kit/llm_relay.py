# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Start the R4 loopback relay and publish a credential-free daily usage total."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import signal
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llm_transport import KST, TERRA, Budget, Relay, api_key, rows

PROFILES = {
    "sol": ("openai", "gpt-6.2-sol"),
    "terra": ("openai", TERRA),
    "sonnet": ("anthropic", "claude-sonnet-5-5"),
    "haiku": ("anthropic", "claude-haiku-5-5"),
    "mini": ("openai", "gpt-5-mini"),
    "opus": ("anthropic", "claude-opus-5-5"),
}
KEY_FIELDS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}
PORT = 8788
BASE = f"http://127.0.0.1:{PORT}/v1"
LIMIT = Decimal(14)


def read_model(path):
    lines = [
        line.partition("=")
        for line in path.read_text().splitlines()
        if line and not line.startswith("#")
    ]
    selection = {key: value for key, sep, value in lines if sep}
    if len(lines) != 2 or set(selection) != {"R4_LLM_PROVIDER", "R4_LLM_MODEL"}:
        raise ValueError("invalid model configuration")
    model = selection["R4_LLM_PROVIDER"], selection["R4_LLM_MODEL"]
    if model not in PROFILES.values():
        raise ValueError("invalid R4 provider and model combination")
    return model


def read_budget_policy(path):
    """Read the public KST schedule packaged with the production relay."""
    if path is None:
        return LIMIT, {}
    config = json.loads(path.read_bytes())
    regular = config["regular_openai_usd"]
    opening = config["opening_openai_usd"]
    second = config["second_day_openai_usd"]
    third = config["third_day_openai_usd"]
    if any(type(value) is not int for value in (regular, third, second, opening)) or not 0 < regular <= third <= second <= opening:
        raise ValueError("invalid R4 daily budget policy")
    day = date.fromisoformat(config["opening_date_kst"])
    return Decimal(regular), {
        day + timedelta(days=offset): Decimal(value)
        for offset, value in enumerate((opening, second, third))
    }


def model_lines(profile):
    provider, model = PROFILES[profile]
    return f"R4_LLM_PROVIDER={provider}\nR4_LLM_MODEL={model}\n"


def summary(journal, now=None, limit=LIMIT):
    now = time.time() if now is None else now
    day = datetime.fromtimestamp(now, KST).date()
    records = [r for r in rows(journal) if r["event"] == "completion"]
    complete = [r for r in records if datetime.fromtimestamp(r["ts"], KST).date() == day]
    recent = [r for r in records if now - 10800 <= r["ts"] < now]
    measured = [r for r in complete if r.get("cost_usd") is not None]
    usd = sum((Decimal(r["cost_usd"]) for r in measured), Decimal(0))
    action_cost={}
    for result in recent:
        if result.get("cost_usd") is None:continue
        name=result.get("route_kind") or result.get("action") or ("forge_tool" if result.get("forge_promotion") else "unknown")
        action_cost[name]=action_cost.get(name,Decimal(0))+Decimal(result["cost_usd"])
    return {
        "date": day.isoformat(),
        "source": "provider_usage",
        "as_of": now,
        "calls": len(complete),
        "metered_calls": len(measured),
        "unmetered_successes": sum(r["status"] == 200 for r in complete)
        - len(measured),
        "input_tokens": sum(r["input_tokens"] for r in measured),
        "output_tokens": sum(r["output_tokens"] for r in measured),
        "estimated_usd": float(usd),
        "limit_usd": int(limit),
        "last_three_hours": {
            "calls": len(recent),
            "unmetered": sum(r.get("status")==200 and r.get("cost_usd") is None for r in recent),
            "estimated_usd": float(sum((Decimal(r.get("cost_usd") or "0") for r in recent), Decimal(0))),
            "cost_by_action": {k:float(v) for k,v in sorted(action_cost.items())},
        },
        "warn": usd >= limit * Decimal(".8"),
        "blocked": usd >= limit,
    }


def publish(path, data):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream)
            stream.write("\n")
            stream.flush()
            os.fchmod(stream.fileno(), 0o444)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


class MeteredRelay(Relay):
    def __init__(self, *, projection, **kw):
        self.projection = projection
        self.journal = kw["budget"].path
        publish(self.projection, summary(self.journal))
        super().__init__(**kw)

    def event(self, row):
        with self.events_lock:
            if self.events is not None:
                from llm_transport import append

                append(self.events, row)
            current = summary(self.journal)
            if row["event"] == "blocked" and self.budget.daily:
                # Refuse further handoffs when the remaining amount cannot fund a call.
                current["blocked"] = True
            publish(self.projection, current)


def require_mode(path, mode, *, directory=False):
    info = path.lstat()
    check = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not check(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != mode
    ):
        raise ValueError("invalid relay path permissions")


def close_on_signal():
    stop = threading.Event()

    def handler(*_):
        stop.set()

    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)
    return stop


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-config", type=Path, required=True)
    parser.add_argument("--credential", type=Path)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--projection", type=Path, required=True)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--cap", type=Decimal, default=LIMIT)
    parser.add_argument("--budget-policy", type=Path)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--whole-run", action="store_true")
    parser.add_argument("--rehearsal-openai-sol", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    require_mode(args.model_config, 0o600)
    require_mode(args.private, 0o700, directory=True)
    if args.rehearsal_openai_sol and not args.whole_run:
        parser.error("the rehearsal model requires a whole-run cap")
    provider, model = read_model(args.model_config)
    credential = args.credential or args.model_config.with_name(provider + ".env")
    require_mode(credential, 0o600)
    token = secrets.token_urlsafe(24) if args.smoke else sys.stdin.readline().strip()
    if len(token) < 24 or not args.cap.is_finite() or args.cap <= 0:
        raise ValueError("invalid relay parameters")
    if not args.whole_run and args.cap > LIMIT:
        raise ValueError("production daily cap exceeds the configured range")
    stop = close_on_signal()
    if not args.whole_run and not args.smoke:
        from llm_failover import production

        return production(args, provider, model, token, stop)
    budget = Budget(args.private / "usage.jsonl", args.cap, daily=not args.whole_run)
    try:
        relay = MeteredRelay(
            key=api_key(credential, KEY_FIELDS[provider]),
            budget=budget,
            events=args.events,
            run_id="r4",
            model=model,
            port=args.port,
            token=token,
            native_anthropic=provider == "anthropic",
            anthropic=provider == "anthropic",
            mini_effort="low",
            agent_effort="low",
            projection=args.projection,
        )
        try:
            if args.smoke:
                before = summary(budget.path)
                request = urllib.request.Request(
                    relay.url + "/chat/completions",
                    data=json.dumps(
                        {
                            "model": model,
                            "max_tokens": 256,
                            "messages": [
                                {"role": "user", "content": "Reply only with OK."}
                            ],
                        }
                    ).encode(),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + token,
                    },
                )
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                try:
                    with opener.open(request, timeout=145) as response:
                        reply = json.load(response)
                except urllib.error.HTTPError as error:
                    print(
                        json.dumps(
                            {
                                "provider": provider,
                                "model": model,
                                "valid": False,
                                "status": error.code,
                            }
                        )
                    )
                    return 2
                after = json.loads(args.projection.read_text())
                meter = {
                    key: after[key] - before[key]
                    for key in (
                        "metered_calls",
                        "input_tokens",
                        "output_tokens",
                        "estimated_usd",
                    )
                }
                valid = (
                    reply["choices"][0]["message"]["content"]
                    .strip()
                    .rstrip(".")
                    .upper()
                    == "OK"
                    and meter["metered_calls"] == 1
                    and meter["input_tokens"] > 0
                    and meter["output_tokens"] > 0
                    and meter["estimated_usd"] > 0
                )
                print(
                    json.dumps(
                        {
                            "provider": provider,
                            "model": model,
                            "valid": valid,
                            **{
                                k: meter[k]
                                for k in (
                                    "metered_calls",
                                    "input_tokens",
                                    "output_tokens",
                                    "estimated_usd",
                                )
                            },
                        }
                    )
                )
                return 0 if valid else 2
            print(relay.server.server_port, flush=True)
            while not stop.wait(30):
                # Keep the KST date current even if the shop remains idle across midnight.
                with relay.events_lock:
                    if (
                        json.loads(args.projection.read_text())["date"]
                        != datetime.now(KST).date().isoformat()
                    ):
                        publish(args.projection, summary(budget.path))
        finally:
            relay.stop()
    finally:
        budget.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, TypeError, IndexError):
        print("R4 relay unavailable", file=sys.stderr)
        raise SystemExit(2) from None
