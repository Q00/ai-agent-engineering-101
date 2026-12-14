# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Text-only loopback transport shared by deployment and local rehearsals."""

from __future__ import annotations

import fcntl
import hmac
import json
import os
import re
import secrets
import shlex
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_UPSTREAM = "https://api.anthropic.com/v1/chat/completions"
ANTHROPIC_NATIVE = "https://api.anthropic.com/v1/messages"
CEILING = Decimal(15)
MILLION = Decimal(1000000)
TERRA = "gpt-6.1-terra"
# Standard, short-context USD per million (input, cached, output, 30m cache write).
# https://developers.openai.com/api/docs/pricing
PRICE = {
    "gpt-6.2-sol": tuple(map(Decimal, ("2", "0.10", "10", "2.50"))),
    TERRA: tuple(map(Decimal, ("0.50", "0.025", "2.50", "0.625"))),
    "gpt-5-mini": tuple(map(Decimal, ("0.25", "0.025", "2", "0"))),
}
MAX_OUTPUT = {"gpt-6.2-sol": 4000, TERRA: 4000, "gpt-5-mini": 4000}
KST = timezone(timedelta(hours=9))
CLAUDE_PRICES = {
    "claude-sonnet-5-5": (Decimal(2), Decimal(10)),
    "claude-sonnet-5": (Decimal(2), Decimal(10)),
    "claude-haiku-4-5": (Decimal(1), Decimal(5)),
    "claude-opus-5-5": (Decimal(4), Decimal(20)),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
}
SAFE_ERRORS = {
    "model_not_found",
    "context_length_exceeded",
    "insufficient_quota",
    "rate_limit_exceeded",
    "invalid_api_key",
    "unsupported_parameter",
    "invalid_request_error",
    "invalid_value",
    "unsupported_value",
}


def api_key(path: Path, field="OPENAI_API_KEY") -> str:
    for raw in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = raw.strip().removeprefix("export ").partition("=")
        if sep and name.strip() == field:
            candidate = shlex.split(value, comments=True)
            if len(candidate) == 1 and candidate[0]:
                return candidate[0]
    raise ValueError("missing API credential field")


def rows(path):
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)


def append(path, item):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


class Budget:
    def __init__(self, path, ceiling=CEILING, *, lock_name="budget.lock", daily=False,
                 calendar_limits=None, clock=time.time):
        self.path = path
        self.ceiling = self.regular_ceiling = ceiling
        self.calendar_limits = calendar_limits or {}
        self.clock = clock
        self.lock = threading.Lock()
        self.exclusive = (path.parent / lock_name).open("a")
        fcntl.flock(self.exclusive, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.daily = daily
        self.day = None
        self.halted = threading.Event()
        self.refresh()

    def refresh(self):
        day = datetime.fromtimestamp(self.clock(), KST).date() if self.daily else None
        if day == self.day and hasattr(self, "total"):
            return
        self.day = day
        self.ceiling = self.calendar_limits.get(day, self.regular_ceiling)
        held = {}
        for row in rows(self.path):
            if not self.daily or datetime.fromtimestamp(row["ts"], KST).date() == day:
                held[row["id"]] = Decimal(row["liability"])
        self.total = sum(held.values(), Decimal(0))
        self.halted.clear()

    def reserve(self, item):
        with self.lock:
            self.refresh()
            amount = Decimal(item["liability"])
            if self.halted.is_set() or self.total + amount >= self.ceiling:
                self.halted.set()
                return False
            append(self.path, item)
            self.total += amount
            return True

    def finish(self, item, prior):
        with self.lock:
            self.refresh()
            actual = Decimal(item["liability"])
            append(self.path, item)
            if (
                not self.daily
                or datetime.fromtimestamp(item["ts"], KST).date() == self.day
            ):
                self.total += actual - prior
                if actual > prior:
                    self.halted.set()

    def current(self):
        with self.lock:
            return str(self.total)

    def close(self):
        self.exclusive.close()


def prepare(data, *, mini_limit=None, anthropic=False):
    model = data.get("model")
    messages = data.get("messages")
    cap = data.get("max_completion_tokens", data.get("max_tokens"))
    if model == "gpt-5-mini" and mini_limit and type(cap) is int and 1 <= cap <= 4000:
        cap = min(cap, mini_limit)
    limits = dict.fromkeys(CLAUDE_PRICES, 4000) if anthropic else MAX_OUTPUT
    if model not in limits or not isinstance(messages, list) or not messages:
        raise ValueError("invalid model or text messages")
    if type(cap) is not int or not 1 <= cap <= limits[model]:
        raise ValueError("invalid completion cap")
    clean = []
    for message in messages:
        if (
            not isinstance(message, dict)
            or message.get("role")
            not in {
                "system",
                "assistant",
                "developer",
                "user",
            }
            or not isinstance(message.get("content"), str)
        ):
            raise ValueError("only text messages are accepted")
        clean.append({"role": message["role"], "content": message["content"]})
    # Byte-level BPE ceiling plus message framing headroom, below the short-context threshold.
    context = (
        2 * sum(len(m["content"].encode("utf-8")) for m in clean)
        + 128 * len(clean)
        + 2048
    )
    if context > 240000:
        raise ValueError("short-context limit")
    if anthropic:
        ip, op = claude_rate(model, context)
        return {
            "model": model,
            "messages": clean,
            "max_tokens": cap,
            "output_config": {"effort": "low"},
        }, (ip * context * 2 + op * cap) / MILLION
    incoming, _, outgoing, cache_write = PRICE[model]
    reserved = ((incoming + cache_write) * context + outgoing * cap) / MILLION
    return {
        "model": model,
        "messages": clean,
        "max_completion_tokens": cap,
        "service_tier": "default",
    }, reserved


def claude_rate(model, prompt_tokens):
    ip, op = CLAUDE_PRICES[model]
    if model == "claude-haiku-5-5" and prompt_tokens > 100000:
        return ip * 5, op * 5
    return ip, op


def measured(model, payload):
    usage = payload.get("usage") or {}
    incoming, outgoing = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if any(type(n) is not int or n < 0 for n in (incoming, outgoing)):
        return None, {}
    if model in CLAUDE_PRICES:
        cached = usage.get("cache_read_input_tokens", 0)
        write = usage.get("cache_creation_input_tokens", 0)
        long_write = (usage.get("cache_creation") or {}).get(
            "ephemeral_1h_input_tokens", 0
        )
        if (
            any(type(n) is not int or n < 0 for n in (cached, write, long_write))
            or long_write > write
        ):
            return None, {}
        ip, op = claude_rate(model, incoming + cached + write)
        cost = (
            ip
            * (
                incoming
                + cached / Decimal(10)
                + (write - long_write) * Decimal("1.25")
                + long_write * 2
            )
            + op * outgoing
        ) / MILLION
        return cost, {
            "input_tokens": incoming,
            "cached_input_tokens": cached,
            "cache_write_tokens": write,
            "cache_write_1h_tokens": long_write,
            "output_tokens": outgoing,
        }
    details = usage.get("prompt_tokens_details") or {}
    cached = int(details.get("cached_tokens") or 0)
    written = int(details.get("cache_write_tokens") or 0)
    reasoning = int(
        (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    )
    if not 0 <= cached <= incoming or not 0 <= reasoning <= outgoing or written < 0:
        return None, {}
    ip, cp, op, wp = PRICE[model]
    if model == "gpt-6.2-sol" and incoming > 272000:
        ip, cp, op, wp = ip * 2, cp * 2, op * Decimal("1.5"), wp * 2
    cost = (
        (incoming - cached) * ip + cached * cp + outgoing * op + written * wp
    ) / MILLION
    return cost, {
        "input_tokens": incoming,
        "cached_input_tokens": cached,
        "cache_write_tokens": written,
        "output_tokens": outgoing,
        "reasoning_tokens": reasoning,
        "answer_tokens": outgoing - reasoning,
    }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def safe_error(data):
    error = data.get("error") or {}
    for field in ("code", "type"):
        if error.get(field) in SAFE_ERRORS:
            return error[field]
    return "upstream_error"


def response_action(payload):
    choice = (payload.get("choices") or [{}])[0]
    content = (choice.get("message") or {}).get("content") or ""
    action, name = None, None
    try:
        candidate = content.strip()
        if candidate.startswith("```"):
            candidate = candidate.split("\n", 1)[-1].rsplit("```", 1)[0]
        move = json.loads(candidate)
        action = move.get("action")
        if action == "forge_tool":
            name = (move.get("args") or {}).get("name")
    except (ValueError, TypeError, AttributeError):
        pass

    def safe(word):
        return (
            word
            if isinstance(word, str)
            and word.isascii()
            and word.replace("_", "").isalnum()
            and len(word) < 48
            else None
        )

    return {
        "finish_reason": safe(choice.get("finish_reason")),
        "action": safe(action),
        "tool": safe(name),
        "answer_chars": len(content),
    }


def native_claude_request(body, *, disable_haiku_thinking=False):
    system = "\n\n".join(
        row["content"]
        for row in body["messages"]
        if row["role"] in {"system", "developer"} and row["content"]
    )
    messages = [
        row
        for row in body["messages"]
        if row["role"] in {"user", "assistant"} and row["content"]
    ]
    thinking = (
        {"type": "between_tools"}
        if body["model"] == "claude-sonnet-5-5"
        else {"type": "adaptive", "display": "omitted"}
    )
    if disable_haiku_thinking and body["model"] == "claude-haiku-5-5":
        thinking = {"type": "disabled"}
    if body["model"] == "claude-haiku-4-5":
        prepared = {k:v for k,v in body.items() if k != "output_config"}
        return dict(prepared,messages=messages,system=system)
    if body["model"] == "claude-sonnet-5":
        thinking = {"type":"disabled"}
    return dict(body, messages=messages, system=system, thinking=thinking)


def native_claude_response(payload):
    stop = {
        "max_tokens": "length",
        "refusal": "content_filter",
        "end_turn": "stop",
        "stop_sequence": "stop",
    }.get(payload.get("stop_reason"), payload.get("stop_reason"))
    content = "".join(
        block["text"]
        for block in payload.get("content", ())
        if block.get("type") == "text" and isinstance(block.get("text"), str)
    )
    usage = payload.get("usage") or {}
    return {
        "provider_stop_reason": payload.get("stop_reason"),
        "choices": [
            {
                "message": {"role": "assistant", "content": content},
                "finish_reason": stop,
            }
        ],
        "usage": {
            "prompt_tokens": usage.get("input_tokens"),
            "completion_tokens": usage.get("output_tokens"),
            "cache_read_input_tokens": usage.get("cache_read_input_tokens", 0),
            "cache_creation_input_tokens": usage.get("cache_creation_input_tokens", 0),
            "cache_creation": usage.get("cache_creation", {}),
        },
    }


class Relay:
    def __init__(
        self,
        key,
        budget,
        events,
        run_id,
        agent_effort=None,
        *,
        mini_limit=None,
        mini_effort=None,
        anthropic=False,
        native_anthropic=False,
        model=None,
        port=0,
        token=None,
        listen=True,
        disable_haiku_thinking=False,
    ):
        self.key, self.budget, self.events, self.run_id = key, budget, events, run_id
        self.agent_effort = agent_effort
        self.mini_effort = mini_effort
        self.anthropic = anthropic
        self.native_anthropic = anthropic and native_anthropic
        self.disable_haiku_thinking = disable_haiku_thinking
        self.token = token or secrets.token_urlsafe(24)
        self.model = model
        self.events_lock = threading.Lock()
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect()
        )
        if not listen:
            return
        relay = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(10)

            def do_POST(self):
                status, payload = 400, {"error": {"code": "bad_request"}}
                if self.path != "/v1/chat/completions":
                    status = 404
                elif not hmac.compare_digest(
                    self.headers.get("Authorization", ""), "Bearer " + relay.token
                ):
                    status = 403
                else:
                    try:
                        size = int(self.headers.get("Content-Length", "0"))
                        if not 1 <= size <= 400000:
                            raise ValueError("body too large")
                        incoming = json.loads(self.rfile.read(size))
                        body, reserved = prepare(
                            incoming,
                            mini_limit=mini_limit,
                            anthropic=anthropic or relay.accepts_anthropic_input(incoming),
                        )
                        if not relay.accepts(body):
                            raise ValueError(
                                "model differs from the private configuration"
                            )
                        status, payload = relay.request(body, reserved)
                    except (ValueError, TypeError, AttributeError, OSError):
                        pass
                output = json.dumps(payload, ensure_ascii=False).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(output)))
                    self.end_headers()
                    self.wfile.write(output)
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        # A completion that outlives its client still counts toward the ceiling.
        self.server.daemon_threads = False
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def event(self, row):
        with self.events_lock:
            append(self.events, row)

    def accepts_anthropic_input(self, body):
        return False

    def accepts(self, body):
        return self.model is None or body["model"] == self.model

    def request(self, body, reserved, *, upstream_timeout=135, routing=None):
        start = time.time()
        if body["model"] in ("gpt-6.2-sol", TERRA) and self.agent_effort:
            body["reasoning_effort"] = self.agent_effort
        if body["model"] == "gpt-5-mini" and self.mini_effort:
            body["reasoning_effort"] = self.mini_effort
        event_ids = sorted(
            {
                event
                for m in body["messages"]
                if m["role"] == "user"
                for event in re.findall(r'"id"\s*:\s*"(m[0-9a-f]{6})"', m["content"])
            }
        )
        kind = (
            "persona"
            if any(
                message["role"] == "user"
                and "You are this person:\n" in message["content"]
                and "credits you can spend today" in message["content"]
                for message in body["messages"][:3]
            )
            else "agent"
        )
        row = {
            "client_kind": kind,
            "event_ids": event_ids,
            "id": uuid.uuid4().hex,
            "run": self.run_id,
            "ts": start,
            "model": body["model"],
            "limit": body.get("max_completion_tokens", body.get("max_tokens")),
            "reasoning_effort": body.get("reasoning_effort"),
            "liability": str(reserved),
            **(routing or {}),
        }
        if not self.budget.reserve({"event": "reserve", **row}):
            self.event(
                {"event": "blocked", **row, "liability": "0", "error": "budget_limit"}
            )
            return 429, {"error": {"code": "budget_limit"}}
        status, error, payload = 502, "transport_error", {}
        try:
            upstream = ANTHROPIC_UPSTREAM if self.anthropic else UPSTREAM
            prepared = body
            headers = {"Authorization": "Bearer " + self.key}
            if self.native_anthropic:
                upstream = ANTHROPIC_NATIVE
                if self.disable_haiku_thinking:
                    prepared = native_claude_request(body, disable_haiku_thinking=True)
                else:
                    prepared = native_claude_request(body)
                headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
            req = urllib.request.Request(
                upstream,
                data=json.dumps(prepared).encode(),
                headers={**headers, "Content-Type": "application/json"},
            )
            with self.opener.open(req, timeout=upstream_timeout) as reply:
                status, payload = reply.status, json.load(reply)
                error = None
                if self.native_anthropic:
                    payload = native_claude_response(payload)
        except urllib.error.HTTPError as exc:
            status = exc.code if 400 <= exc.code < 600 else 502
            try:
                error = safe_error(json.load(exc))
            except (ValueError, AttributeError):
                error = "upstream_error"
        except (OSError, ValueError, AttributeError):
            status = 502
        cost, usage = measured(body["model"], payload) if status == 200 else (None, {})
        if status in (400, 401, 403, 404, 429):
            liability = Decimal(0)  # The API rejected the request before completion.
        else:
            liability = reserved if cost is None else cost
        result = {
            "event": "completion",
            **row,
            **usage,
            "seconds": round(time.time() - start, 3),
            "status": status,
            "error": error,
            "cost_usd": None if cost is None else str(cost),
            "liability": str(liability),
        }
        if status == 200:
            result.update(response_action(payload))
        self.budget.finish(result, reserved)
        self.event(result)
        return (
            (status, payload) if status == 200 else (status, {"error": {"code": error}})
        )

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
