#!/usr/bin/env python3
"""OpenAI-compatible LLM proxy for the Round 4 kit: Anthropic's Messages API with prompt caching, effort control,
model switching and a hard budget.

The kit (scripts/round4/agent_kit.py, read-only) calls any OpenAI-compatible endpoint with {model, messages,
max_tokens: 4000} and nothing else. Anthropic's own OpenAI-compatible endpoint would bill the whole prompt on every
step (no prompt caching), leave thinking depth at the model default (no effort), and keep the API key in the kit's
process. This proxy sits in between, on 127.0.0.1 only:

    kit --(OpenAI chat.completions + local bearer token)--> llm_proxy --(anthropic SDK, Messages API)--> Anthropic

    python ops/llm_proxy.py serve  [--config ops/llm.json]     run the proxy
    python ops/llm_proxy.py token  <client> [--config ...]     print that client's local token (creates it if missing)
    python ops/llm_proxy.py budget [--config ...]              print the spend summary (reads the ledger)

Kit side (the client's entry in llm.json decides the model; AGENT_LLM_MODEL only matters for "model": null):
    AGENT_LLM_BASE=http://127.0.0.1:8790/v1  AGENT_LLM_MODEL=claude-sonnet-5-5
    AGENT_LLM_KEY=$(.venv/bin/python ops/llm_proxy.py token agent)

Per call (POST /v1/chat/completions):
  - Auth: the bearer token names a client. Tokens live in ~/.config/ai-agent-market/r4_proxy_tokens.key (JSON, mode
    600; the .key suffix keeps forged tools from opening it). Unknown token: 401. A client without an entry under
    "clients" in llm.json: 403.
  - Config: llm.json is re-read whenever its mtime changes, so model, effort, caps and prices can change while the
    kit keeps running. Relative paths in it start at the agent folder (the folder above ops/).
  - Messages: system/developer -> top-level system; consecutive same-role turns merged; a leading assistant turn gets
    a user turn before it; empty text gets a placeholder (the API rejects empty text blocks); temperature/top_p are
    dropped (Claude 5 models reject them); stream, tools and n > 1 are refused with 400.
  - Prompt caching: an explicit breakpoint on the system prompt (the kit's WORLD+FORMAT, the same in every run), one
    on the first user message (the run's context, the same for every step of a run, even after the kit trims old
    steps) and top-level automatic caching for the growing tail, so each step reads everything before it from cache.
  - Effort through output_config.effort; server-side refusal fallback (fallbacks "default", beta
    server-side-fallback-2026-07-01) for the models listed under "fallbacks" (Haiku has none).
  - Answers the kit could not read (per client, opt-in; all seen in live tests on 2026-11-19):
      "repair": true   Claude 5 models sometimes write a move as tool-call markup (<invoke ...>, <parameter ...>)
                       around or instead of the kit's JSON, and Haiku at low effort sometimes drops the last closing
                       brace. The kit's strict parse() then loses the step. With repair the kit gets the move as
                       one clean JSON object; the ledger notes each repair ("markup", "json", "xml_call"). An answer
                       cut by max_tokens is never completed into a move (that would send half a reply), nor is a
                       call with an unclosed parameter or a reply without text: the kit then asks again.
      "stop": [...]    stop sequences; "</invoke>" ends an answer that slipped into markup before it runs on
                       (one such Haiku answer ran to its 12,000-token cap).
      "system_replace": [[old, new], ...]  constant edits of the caller's system text. The kit's FORMAT asks for
                       "thought": "<your reasoning>"; Claude Sonnet 5.5 declined 6 of 9 kit steps for that with
                       reasoning_extraction, and 0 of 7 once it asked for one short sentence on why instead.
      "system_suffix"  a constant block after the caller's system prompt. Careful: a suffix telling the model not
                       to include internal XML tags made Sonnet 5.5 decline every step. Measure any suffix first.
      "refusal_fallback": a model to try once more when the answer is a refusal (server-side fallback never
                       retries reasoning_extraction; Claude Haiku 5.5 has no such classifier). Both attempts are in
                       the ledger.
    A refusal comes back with empty content (any text written before the decline is discarded, as the API docs
    say) and finish_reason content_filter. An answer with no text at all (e.g. max_tokens spent on thinking) is
    marked empty_answer in the ledger.
  - Budget: one JSON line per call in the ledger (tokens, cost, latency, status; never prompt text or keys). Days
    follow day_tz. Past budget.daily_usd today or budget.hourly_usd this clock hour, calls run on
    budget.downgrade_model; past budget.total_usd: 429 "budget exhausted" (or the downgrade model, if
    on_total_exhausted is "downgrade"). A client entry may carry its own daily_usd / hourly_usd / total_usd with
    on_cap "downgrade" (default) or "refuse".
  - Keep-alive: the kit opens its connection with a 60 s socket timeout, so a call that thinks longer would fail in
    the kit (and be paid twice when the kit asks again). After keepalive.after_s the proxy commits to status 200 and
    sends one space every keepalive.every_s until the answer is ready; JSON allows leading whitespace. An upstream
    error after that point arrives as an OpenAI error object in the 200 body (the kit counts a body without
    "choices" as a failed call). The kit itself gives up at 180 s; the proxy's upstream deadline is timeout_s (170).
  - Upstream: one SDK call (max_retries=0) plus at most `retries` (1) retry for 408/409/429/5xx/connection errors
    when it still fits the deadline (never against x-should-retry: false, never for a spend-limit 429). Errors map
    to OpenAI-style error JSON: 429 keeps retry-after, upstream 401/402/403/5xx become 502, 529 becomes 503,
    timeouts 504, 400/404/413 pass through. A request the proxy cannot use is always answered (400/411/413/500 JSON).

GET /healthz, GET /budget ({today_usd, hour_usd, total_usd, caps, models: {client: effective model}, by_model,
by_client}), GET /v1/models.

Anthropic key: env ANTHROPIC_API_KEY, else the file named by env ANTHROPIC_KEY_FILE, else
~/.config/ai-agent-market/r4_anthropic.key, else ~/.config/ai-agent-market/anthropic_api_key (with a warning: forged
tools can open a file whose name does not end in .key).
"""
import argparse
import hmac
import json
import os
import re
import secrets
import signal
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent          # <agent>/ops
ROOT = HERE.parent                              # <agent>: relative paths in llm.json start here
CONF_DIR = Path.home() / ".config" / "ai-agent-market"
DEFAULT_CONFIG = HERE / "llm.json"
KEY_FILES = (CONF_DIR / "r4_anthropic.key", CONF_DIR / "anthropic_api_key")
VERSION = "r4-llm-proxy/1"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# models that take output_config.effort (Claude Haiku 4.5 and older reject it)
EFFORT_MODELS = ("claude-opus-5", "claude-sonnet-5", "claude-haiku-5", "claude-fable", "claude-mythos",
                 "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-4-6", "claude-opus-4-5")
FINISH = {"end_turn": "stop", "stop_sequence": "stop", "pause_turn": "stop", "max_tokens": "length",
          "model_context_window_exceeded": "length", "refusal": "content_filter", "tool_use": "tool_calls"}
EMPTY = {"user": "(empty message)", "assistant": "(no answer)"}
START = "(start)"
MAX_BODY = 16 * 1024 * 1024
MAX_OUTPUT = 128_000                                # the largest max_tokens of the Claude 5 models
CLIENT_NAME = re.compile(r"[A-Za-z0-9_.-]{1,64}")
PRICE_KEYS = ("input", "output", "cache_write", "cache_write_1h", "cache_read")

# USD per 1M tokens. Source: https://platform.claude.com/docs/en/about-claude/pricing (fetched 2026-11-19), which
# agrees with the claude-api skill's shared/model-migration.md. cache_write = 5-minute TTL writes, cache_write_1h =
# 1-hour TTL writes, cache_read = cache hits and refreshes. Haiku 5.5 has a second rate card for prompts over 100,000
# tokens (input + cache writes + cache reads), applied to the whole request. llm.json "prices" overrides these.
DEFAULT_PRICES = {
    "claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_write": 5.0, "cache_write_1h": 8.0, "cache_read": 0.20},
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_write_1h": 4.0, "cache_read": 0.10},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_write_1h": 0.20,
                         "cache_read": 0.01,
                         "long": {"over": 100_000, "input": 0.50, "output": 2.50, "cache_write": 0.625,
                                  "cache_write_1h": 1.0, "cache_read": 0.05}},
    # server-side fallback targets: a fallback attempt is billed at its own model's rates
    "claude-sonnet-5": {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_write_1h": 4.0, "cache_read": 0.20},
    "claude-opus-5": {"input": 5.0, "output": 25.0, "cache_write": 6.25, "cache_write_1h": 10.0, "cache_read": 0.50},
    "claude-opus-4-8": {"input": 5.0, "output": 25.0, "cache_write": 6.25, "cache_write_1h": 10.0, "cache_read": 0.50},
}

DEFAULTS = {
    "listen": "127.0.0.1:8790",
    "day_tz": "Asia/Seoul",
    "ledger": "logs/llm_usage.jsonl",
    "tokens_file": str(CONF_DIR / "r4_proxy_tokens.key"),
    "timeout_s": 170,
    "retries": 1,
    "retry_max_wait_s": 20,
    "retry_backoff_s": 2.0,
    "keepalive": {"after_s": 5, "every_s": 5},
    "clients": {},
    "budget": {"total_usd": None, "daily_usd": None, "hourly_usd": None, "downgrade_model": None,
               "on_total_exhausted": "refuse"},
    "fallbacks": {},
    "prices": {},
}

_log_lock = threading.Lock()


def log(msg):
    with _log_lock:
        sys.stderr.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        sys.stderr.flush()


def _sdk():
    import anthropic                            # imported late: `token` and `budget` work without the SDK
    return anthropic


class ProxyError(Exception):
    """An answer to the caller in OpenAI's error shape."""

    def __init__(self, status, type_, message, code=None, headers=None, extra=None):
        super().__init__(message)
        self.status, self.type, self.message = status, type_, message
        self.code, self.headers, self.extra = code or type_, dict(headers or {}), dict(extra or {})

    def body(self):
        return {"error": dict({"message": self.message, "type": self.type, "param": None, "code": self.code,
                               "status": self.status}, **self.extra)}


def error_body(status, type_, message, code=None):
    return ProxyError(status, type_, message, code).body()


# --- config

def resolve_path(p):
    p = Path(os.path.expanduser(str(p)))
    return p if p.is_absolute() else (ROOT / p)


def _usd(v, what):
    if v is None:
        return None
    v = float(v)
    if v < 0:
        raise ValueError(f"{what} must be >= 0")
    return v


def normalize(raw):
    """llm.json as written -> the settings the proxy runs on. Raises ValueError on anything it cannot use."""
    if not isinstance(raw, dict):
        raise ValueError("llm.json must hold a JSON object")
    cfg = dict(DEFAULTS)
    cfg.update({k: v for k, v in raw.items() if not str(k).startswith("_")})
    for k in ("clients", "budget", "fallbacks", "prices", "keepalive"):
        if cfg.get(k) is not None and not isinstance(cfg[k], dict):
            raise ValueError(f"{k} must be a JSON object, not {type(cfg[k]).__name__}")
    host, _, port = str(cfg["listen"]).rpartition(":")
    if host not in ("127.0.0.1", "localhost") or not port.isdigit():
        raise ValueError(f"listen must be 127.0.0.1:<port>, not {cfg['listen']!r} (the proxy binds loopback only)")
    cfg["host"], cfg["port"] = "127.0.0.1", int(port)
    cfg["tz"] = ZoneInfo(str(cfg["day_tz"]))
    cfg["ledger"] = resolve_path(cfg["ledger"])
    cfg["tokens_file"] = resolve_path(cfg["tokens_file"])
    ka = dict(DEFAULTS["keepalive"], **(cfg.get("keepalive") or {}))
    cfg["keepalive"] = {"after_s": max(0.0, float(ka["after_s"])), "every_s": max(0.05, float(ka["every_s"]))}
    for k in ("timeout_s", "retry_max_wait_s", "retry_backoff_s"):
        cfg[k] = float(cfg[k])
    cfg["retries"] = max(0, int(cfg["retries"]))
    b = dict(DEFAULTS["budget"], **{k: v for k, v in (cfg.get("budget") or {}).items() if not str(k).startswith("_")})
    for k in ("total_usd", "daily_usd", "hourly_usd"):
        b[k] = _usd(b.get(k), f"budget.{k}")
    if b["on_total_exhausted"] not in ("refuse", "downgrade"):
        raise ValueError("budget.on_total_exhausted must be 'refuse' or 'downgrade'")
    if b["downgrade_model"] is not None and not str(b["downgrade_model"]).startswith("claude-"):
        raise ValueError("budget.downgrade_model must be a claude-* model id or null")
    cfg["budget"] = b
    clients = {}
    for name, c in (cfg.get("clients") or {}).items():
        if str(name).startswith("_"):
            continue
        if not CLIENT_NAME.fullmatch(str(name)) or not isinstance(c, dict):
            raise ValueError(f"clients.{name}: a client is a name [A-Za-z0-9_.-] with an object of settings")
        cc = {"model": c.get("model"), "effort": c.get("effort"), "max_tokens": c.get("max_tokens"),
              "cache": bool(c.get("cache", True)), "cache_ttl": c.get("cache_ttl", "5m"),
              "thinking": c.get("thinking"), "timeout_s": float(c.get("timeout_s") or cfg["timeout_s"]),
              "on_cap": c.get("on_cap", "downgrade"), "system_suffix": c.get("system_suffix") or None,
              "repair": bool(c.get("repair", False)), "refusal_fallback": c.get("refusal_fallback") or None,
              "stop": c.get("stop") or [], "system_replace": c.get("system_replace") or []}
        if cc["system_suffix"] is not None and not isinstance(cc["system_suffix"], str):
            raise ValueError(f"clients.{name}.system_suffix must be a string or null")
        if not isinstance(cc["stop"], list) or not all(isinstance(s, str) and s.strip() for s in cc["stop"]):
            raise ValueError(f"clients.{name}.stop must be a list of non-blank strings")
        if not isinstance(cc["system_replace"], list) or not all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p) and p[0]
                for p in cc["system_replace"]):
            raise ValueError(f"clients.{name}.system_replace must be a list of [old, new] string pairs")
        if cc["refusal_fallback"] is not None and not str(cc["refusal_fallback"]).startswith("claude-"):
            raise ValueError(f"clients.{name}.refusal_fallback must be a claude-* model id or null")
        for k in ("daily_usd", "hourly_usd", "total_usd"):
            cc[k] = _usd(c.get(k), f"clients.{name}.{k}")
        if cc["model"] is not None and not str(cc["model"]).startswith("claude-"):
            raise ValueError(f"clients.{name}.model must be a claude-* model id or null (null: use the request's)")
        if cc["effort"] is not None and cc["effort"] not in EFFORTS:
            raise ValueError(f"clients.{name}.effort must be one of {EFFORTS} or null")
        if cc["max_tokens"] is not None and (isinstance(cc["max_tokens"], bool) or not isinstance(cc["max_tokens"], int)
                                             or not 1 <= cc["max_tokens"] <= MAX_OUTPUT):
            raise ValueError(f"clients.{name}.max_tokens must be an integer from 1 to {MAX_OUTPUT}, or null")
        if cc["cache_ttl"] not in ("5m", "1h"):
            raise ValueError(f"clients.{name}.cache_ttl must be '5m' or '1h'")
        if cc["on_cap"] not in ("downgrade", "refuse"):
            raise ValueError(f"clients.{name}.on_cap must be 'downgrade' or 'refuse'")
        if cc["thinking"] is not None and (not isinstance(cc["thinking"], dict) or cc["thinking"].get("type") not in
                                           ("adaptive", "disabled", "between_tools")):
            raise ValueError(f"clients.{name}.thinking must be null or {{type: adaptive|disabled|between_tools}}")
        clients[str(name)] = cc
    cfg["clients"] = clients
    prices = {m: dict(p) for m, p in DEFAULT_PRICES.items()}
    for m, p in (cfg.get("prices") or {}).items():
        if str(m).startswith("_"):
            continue
        card = ("input", "output", "cache_write", "cache_read")
        if not isinstance(p, dict) or any(not isinstance(p.get(k), (int, float)) for k in card):
            raise ValueError(f"prices.{m} needs input, output, cache_write and cache_read (USD per 1M tokens)")
        long_ = p.get("long")
        if long_ is not None and (not isinstance(long_, dict) or not isinstance(long_.get("over"), int)
                                  or any(not isinstance(long_.get(k), (int, float)) for k in card)):
            # a broken second rate card would make every call on that model fail to be costed (and so not counted)
            raise ValueError(f"prices.{m}.long needs over (tokens) plus input, output, cache_write and cache_read")
        prices[str(m)] = dict(p)
    cfg["prices"] = prices
    fallbacks = {}
    for m, f in (cfg.get("fallbacks") or {}).items():
        if str(m).startswith("_") or f in (None, False):
            continue
        if f != "default" and not (isinstance(f, list) and all(isinstance(x, dict) and x.get("model") for x in f)):
            raise ValueError(f"fallbacks.{m} must be \"default\" or a list of {{model: ...}}")
        fallbacks[str(m)] = f
    cfg["fallbacks"] = fallbacks
    return cfg


class Config:
    """llm.json, re-read when its mtime or size changes. A file that does not parse keeps the last good settings."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.lock = threading.Lock()
        self.stamp, self.data, self.version, self.error = None, None, 0, None
        self.get()
        if self.data is None:
            raise SystemExit(f"[proxy] cannot use {self.path}: {self.error}")

    def get(self):
        with self.lock:
            try:
                st = self.path.stat()
            except OSError as e:
                self.error = f"{type(e).__name__}: {e}"
                return self.data
            stamp = (st.st_mtime_ns, st.st_size)
            if stamp != self.stamp:
                self.stamp = stamp
                try:
                    data = normalize(json.loads(self.path.read_text(encoding="utf-8")))
                except Exception as e:              # whatever is wrong with the file, the last good settings stay
                    self.error = f"{type(e).__name__}: {e}"
                    if self.data is not None:
                        log(f"[config] {self.path.name} not applied ({self.error}); keeping version {self.version}")
                    return self.data
                if self.data is not None and (data["host"], data["port"]) != (self.data["host"], self.data["port"]):
                    log("[config] listen changed: it takes effect after a restart")
                self.data, self.version = data, self.version + 1
                log(f"[config] {self.path.name} version {self.version}: " + ", ".join(
                    f"{n}={c['model'] or 'request'}/{c['effort'] or '-'}" for n, c in data["clients"].items()))
            return self.data


# --- local tokens

def write_private(path, data):
    """Write JSON with mode 600; the temporary name also ends in .key so forged tools never see it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f".{path.stem}.{os.getpid()}.tmp.key")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def ensure_token(path, client):
    """The client's token from the store at path, made (and the store created) when missing."""
    if not CLIENT_NAME.fullmatch(client):
        raise SystemExit(f"[token] a client name is [A-Za-z0-9_.-], 1-64 characters: {client!r}")
    path = Path(path)
    data = {"clients": {}}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("clients"), dict):
            raise SystemExit(f"[token] {path} is not a token store ({{\"clients\": {{name: token}}}})")
        if path.stat().st_mode & 0o077:
            os.chmod(path, 0o600)
    token = data["clients"].get(client)
    if not token:
        token = "r4p-" + secrets.token_urlsafe(32)
        data["clients"][client] = token
        data.setdefault("about", "local bearer tokens for ops/llm_proxy.py (client -> token); keep this file private")
        write_private(path, data)
    return token


class Tokens:
    """token -> client, re-read when the store changes (so `token <client>` works while the proxy runs)."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.stamp, self.by_token = None, {}

    def _reload(self):
        try:
            st = self.path.stat()
        except OSError:
            self.stamp, self.by_token = None, {}
            return
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self.stamp:
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            clients = data.get("clients") if isinstance(data, dict) else None
        except (OSError, ValueError, RecursionError) as e:
            log(f"[tokens] {self.path.name} unreadable ({type(e).__name__}); keeping the tokens loaded before")
            return
        if not isinstance(clients, dict):           # not a token store: no token is accepted until it is one again
            log(f"[tokens] {self.path.name} has no clients object; every token is refused until it does")
            clients = {}
        self.by_token = {t: str(c) for c, t in clients.items() if isinstance(t, str) and t}
        self.stamp = stamp
        if st.st_mode & 0o077:
            log(f"[tokens] warning: {self.path} is readable by other users; chmod 600 it")

    def client_for(self, header):
        scheme, _, token = (header or "").strip().partition(" ")
        token = token.strip()
        if scheme.lower() != "bearer" or not token:
            return None
        with self.lock:
            self._reload()
            found = None
            for t, c in self.by_token.items():        # compare every token, in constant time each
                if hmac.compare_digest(t.encode(), token.encode()):
                    found = c
            return found


# --- the ledger and the budget

def row_of(e):
    def n(k):
        try:
            return int(e.get(k) or 0)
        except (TypeError, ValueError):
            return 0
    try:
        cost = float(e.get("cost_usd") or 0)
        ts = float(e.get("ts") or 0)
    except (TypeError, ValueError):
        cost, ts = 0.0, 0.0
    return {"ts": ts, "client": e.get("client"), "model": e.get("model"), "cost": cost, "status": e.get("status"),
            "in": n("input_tokens"), "cw": n("cache_creation_input_tokens"), "cr": n("cache_read_input_tokens"),
            "out": n("output_tokens")}


class Ledger:
    """One JSON line per call, append-only. The file is the source of truth: rows appended by another process are
    picked up on the next read."""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.offset, self.rows, self.ident = 0, [], None

    def _sync(self):
        try:
            st = self.path.stat()
        except OSError:
            return
        size, ident = st.st_size, (st.st_dev, st.st_ino)
        if size < self.offset or ident != self.ident:   # truncated, or replaced by another file: read it again
            self.offset, self.rows, self.ident = 0, [], ident
        if size == self.offset:
            return
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            chunk = f.read(size - self.offset)
        end = chunk.rfind(b"\n") + 1                # complete lines only
        for line in chunk[:end].splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                self.rows.append(row_of(e))
        self.offset += end

    def append(self, entry):
        data = (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8")
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            try:
                os.write(fd, data)
            finally:
                os.close(fd)
            self._sync()

    def snapshot(self):
        with self.lock:
            self._sync()
            return list(self.rows)


def windows(now, tz):
    """((day start, day end), (hour start, hour end)) around now, as epoch seconds, days and hours in tz."""
    local = datetime.fromtimestamp(now, tz)
    d0 = datetime(local.year, local.month, local.day, tzinfo=tz)
    h0 = local.replace(minute=0, second=0, microsecond=0)
    return (d0.timestamp(), (d0 + timedelta(days=1)).timestamp()), (h0.timestamp(), h0.timestamp() + 3600)


def spend(rows, win, client=None):
    (d0, d1), (h0, h1) = win
    s = {"total": 0.0, "today": 0.0, "hour": 0.0}
    for r in rows:
        if (client is not None and r["client"] != client) or not r["cost"]:
            continue
        s["total"] += r["cost"]
        if d0 <= r["ts"] < d1:
            s["today"] += r["cost"]
        if h0 <= r["ts"] < h1:
            s["hour"] += r["cost"]
    return s


def price_for(prices, model):
    model = str(model or "")
    p = prices.get(model)
    if p is None:                                   # a dated id of a priced model: the longest priced prefix
        prefix = max((m for m in prices if model.startswith(m + "-")), key=len, default=None)
        p = prices.get(prefix) if prefix else None
    if p is None:                                   # unknown model: the dearest known rates, so the budget errs safe
        p = {k: max(float(v.get(k) or 0) for v in prices.values()) for k in PRICE_KEYS}
        p["unknown"] = True
    return p


def cost_of(prices, model, t):
    """USD for one attempt's token counts t (input_tokens, cache_creation_input_tokens, cache_write_1h,
    cache_read_input_tokens, output_tokens) on model."""
    p = price_for(prices, model)
    prompt = t["input_tokens"] + t["cache_creation_input_tokens"] + t["cache_read_input_tokens"]
    if isinstance(p.get("long"), dict) and prompt > int(p["long"].get("over") or 0):
        p = p["long"]
    w1h = min(t.get("cache_write_1h", 0), t["cache_creation_input_tokens"])
    w5m = t["cache_creation_input_tokens"] - w1h
    usd = (t["input_tokens"] * p["input"] + w5m * p["cache_write"]
           + w1h * float(p.get("cache_write_1h") or 2 * p["input"])
           + t["cache_read_input_tokens"] * p["cache_read"] + t["output_tokens"] * p["output"])
    return usd / 1e6


def tokens_of(u):
    def g(k):
        return int(getattr(u, k, 0) or 0)
    cc = getattr(u, "cache_creation", None)
    return {"input_tokens": g("input_tokens"), "cache_creation_input_tokens": g("cache_creation_input_tokens"),
            "cache_read_input_tokens": g("cache_read_input_tokens"), "output_tokens": g("output_tokens"),
            "cache_write_1h": int(getattr(cc, "ephemeral_1h_input_tokens", 0) or 0) if cc is not None else 0}


def usage_parts(resp, model):
    """[(model, tokens)] for every billed attempt, and whether a fallback model served the answer. Top-level usage
    covers only the attempt that produced the message; after a server-side fallback, usage.iterations has them all."""
    u = resp.usage
    its = [i for i in (getattr(u, "iterations", None) or []) if getattr(i, "type", "") in
           ("message", "fallback_message")]
    fell_back = any(i.type == "fallback_message" for i in its)
    if fell_back or len(its) > 1:
        return [(getattr(i, "model", None) or model, tokens_of(i)) for i in its], fell_back
    return [(getattr(resp, "model", None) or model, tokens_of(u))], fell_back


# --- OpenAI messages -> Messages API

def cache_marker(ttl):
    return {"type": "ephemeral", "ttl": "1h"} if ttl == "1h" else {"type": "ephemeral"}


def texts(content, i):
    if content is None:
        return []
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        out = []
        for j, part in enumerate(content):
            if isinstance(part, str):
                out.append(part)
            elif isinstance(part, dict) and part.get("type") in ("text", "input_text", "output_text"):
                out.append(str(part.get("text") or ""))
            else:
                kind = part.get("type") if isinstance(part, dict) else type(part).__name__
                raise ProxyError(400, "invalid_request_error",
                                 f"messages[{i}].content[{j}]: part type {kind!r} is not supported (text only)")
        return out
    raise ProxyError(400, "invalid_request_error", f"messages[{i}].content must be a string or a list of text parts")


def convert(messages, cache=True, ttl="5m", suffix=None, replace=()):
    """OpenAI chat messages -> (system blocks or None, Messages API messages), with the cache breakpoints placed.
    suffix: the client's constant addition to the system prompt, as its own block after the caller's.
    replace: [old, new] pairs applied to the caller's system text (constant, so the prefix still caches)."""
    if not isinstance(messages, list) or not messages:
        raise ProxyError(400, "invalid_request_error", "messages must be a non-empty list")
    system, turns, first_user = [], [], None
    for i, m in enumerate(messages):
        if not isinstance(m, dict):
            raise ProxyError(400, "invalid_request_error", f"messages[{i}] must be an object")
        role = m.get("role")
        if role in ("system", "developer"):
            system += [t for t in texts(m.get("content"), i) if t.strip()]
            continue
        if role not in ("user", "assistant"):
            raise ProxyError(400, "invalid_request_error",
                             f"messages[{i}]: role {role!r} is not supported (system, developer, user, assistant)")
        if m.get("tool_calls") or m.get("function_call"):
            raise ProxyError(400, "invalid_request_error", f"messages[{i}]: tool calls are not supported")
        parts = [t for t in texts(m.get("content"), i) if t.strip()] or [EMPTY[role]]
        if turns and turns[-1][0] == role:
            turns[-1][1].extend(parts)
        else:
            turns.append((role, list(parts)))
        if role == "user" and first_user is None:
            first_user = (len(turns) - 1, len(turns[-1][1]) - 1)    # the end of the first user message as sent
    if not turns:
        raise ProxyError(400, "invalid_request_error", "messages need at least one user message")
    if turns[0][0] != "user":
        turns.insert(0, ("user", [START]))
        first_user = (first_user[0] + 1, first_user[1]) if first_user else None
    out = [{"role": r, "content": [{"type": "text", "text": t} for t in parts]} for r, parts in turns]
    if cache and first_user is not None:
        out[first_user[0]]["content"][first_user[1]]["cache_control"] = cache_marker(ttl)
    joined = "\n\n".join(system)
    for old, new in replace:
        joined = joined.replace(old, new)
    blocks = [{"type": "text", "text": joined}] if joined.strip() else []
    if suffix and suffix.strip():
        blocks.append({"type": "text", "text": suffix})
    if blocks and cache:
        blocks[-1]["cache_control"] = cache_marker(ttl)
    return blocks or None, out


# --- answers that leaked tool-call markup

MARKUP = re.compile(r"</?(?:invoke|parameter|function_calls|function_results|thinking|antml:[A-Za-z_]+)\b[^>]*>")
INVOKE = re.compile(r'<invoke\s+name="([^"]+)"\s*>')
PARAM = re.compile(r'<parameter\s+name="([^"]+)"\s*>(.*?)</parameter>', re.S)


def first_move(text):
    """The kit's parse(): the first JSON object in the text whose "action" is a string, or None."""
    dec, i = json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict) and isinstance(obj.get("action"), str):
            return obj
        i = text.find("{", i + 1)
    return None


def _value(v):
    v = v.strip()
    try:
        return json.loads(v)                        # objects, lists, numbers, true/false/null, quoted strings
    except ValueError:
        return v


LOOSE_ENDS = ("", "}", "}}", "}}}", '"}', '"}}', '"}}}')


def loose_move(text, starts=20):
    """A move the kit's strict parse() misses: raw control characters (newlines) inside strings, or closing braces
    or a closing quote missing at the very end of the answer."""
    dec, i = json.JSONDecoder(strict=False), text.find("{")
    while i >= 0 and starts > 0:
        starts -= 1
        for end in LOOSE_ENDS:
            try:
                obj, _ = dec.raw_decode(text + end, i)
            except ValueError:
                continue
            if isinstance(obj, dict) and isinstance(obj.get("action"), str):
                return obj
            break                                   # it decoded, but it is not a move: try the next "{"
        i = text.find("{", i + 1)
    return None


OPEN_PARAM = re.compile(r'<parameter\s+name="[^"]+"\s*>')


def repair(text, stop=None):
    """(text, how): the kit's move as one clean JSON object when the answer would otherwise lose the step.
      "markup"    a JSON move plus leaked tool-call markup (<invoke>, <parameter>, internal tags): the move alone
      "json"      almost-JSON (raw newlines in strings, a missing closing brace or quote): the move re-serialized
      "xml_call"  a move written only as tool-call markup: rebuilt as {"thought", "action", "args"}
    stop is the answer's stop_reason. A cut answer (max_tokens, or a stop sequence inside the JSON) is never
    completed into a move: closing it would send e.g. half a customer reply. Neither is a call with a parameter left
    open, a reply without text, or a call whose closing tag never came before max_tokens; the kit then asks again.
    Anything else (including every answer the kit already reads cleanly) comes back unchanged with how None."""
    marked = bool(MARKUP.search(text))
    move = first_move(text)
    if move is not None:
        return (json.dumps(move, ensure_ascii=False), "markup") if marked else (text, None)
    if stop in (None, "end_turn"):                  # the model ended the answer itself: a lost brace, not a cut
        move = loose_move(text)
        if move is not None:
            return json.dumps(move, ensure_ascii=False), "json"
    if not marked:
        return text, None
    call = INVOKE.search(text)
    if call:                                        # only the first call's own parameters
        close = text.find("</invoke>", call.end())
        nxt = INVOKE.search(text, call.end())
        if nxt and (close < 0 or nxt.start() < close):
            close = nxt.start()                     # a second call began before this one was closed
        if close < 0 and stop == "max_tokens":
            return text, None
        block = text[call.end(): close if close >= 0 else len(text)]
    elif stop == "max_tokens":
        return text, None
    else:
        block = text
    pairs = PARAM.findall(block)
    if len(pairs) != len(OPEN_PARAM.findall(block)):
        return text, None                           # a parameter without its closing tag: cut off or malformed
    params = dict(pairs)
    action = call.group(1) if call else None
    if action is None or action in ("action", "move"):
        action = str(params.pop("action", "")).strip() or None
    if not action or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", action):
        return text, None
    args = _value(params.pop("args")) if "args" in params else None
    if not isinstance(args, dict):
        args = {k: _value(v) for k, v in params.items() if k != "thought"}
    if action == "reply" and not str(args.get("text") or "").strip():
        return text, None                           # an empty reply would go out to the customer as is
    head = text[:call.start()] if call else text[:text.find("<")]
    thought = str(params.get("thought") or MARKUP.sub("", head)).strip()[:500]
    return json.dumps({"thought": thought, "action": action, "args": args}, ensure_ascii=False), "xml_call"


def supports_effort(model):
    return str(model).startswith(EFFORT_MODELS)


def thinking_for(spec, model, effort):
    """The client's optional thinking setting, sent only where the model accepts it."""
    if not spec:
        return None
    kind = spec.get("type")
    if kind == "adaptive":
        return {"type": "adaptive"}
    if effort in ("xhigh", "max"):
        return None
    if kind == "disabled" and not str(model).startswith(("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable",
                                                         "claude-mythos")):
        return {"type": "disabled"}
    if kind == "between_tools" and str(model).startswith("claude-sonnet-5-5"):
        return {"type": "between_tools"}
    return None


def caller_max_tokens(body):
    """The request's own output cap (used when the client's llm.json entry sets none), checked before any call."""
    for k in ("max_completion_tokens", "max_tokens"):
        v = body.get(k)
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= MAX_OUTPUT:
            raise ProxyError(400, "invalid_request_error",
                             f"{k} must be an integer from 1 to {MAX_OUTPUT}, not {v!r}"[:300])
        return v
    return 4096


def stop_sequences(stop):
    if isinstance(stop, str):
        stop = [stop]
    if not isinstance(stop, list):
        return []
    return [s for s in stop if isinstance(s, str) and s.strip()][:8]


def map_upstream_error(e):
    sdk = _sdk()
    if isinstance(e, sdk.APITimeoutError):
        return ProxyError(504, "timeout", "the model did not answer before the proxy's deadline", "upstream_timeout")
    if isinstance(e, sdk.APIConnectionError):
        return ProxyError(502, "upstream_connection_error", f"cannot reach Anthropic ({type(e).__name__})")
    if isinstance(e, sdk.APIStatusError):
        s = e.status_code
        headers = {}
        retry_after = e.response.headers.get("retry-after") if getattr(e, "response", None) is not None else None
        if s == 429:
            status = 429
        elif s == 529:
            status = 503
        elif s in (401, 402, 403) or s >= 500:
            status = 502                            # the proxy's own key, account or upstream: not the caller's fault
        else:
            status = s
        if retry_after and status in (429, 503):
            headers["Retry-After"] = retry_after
        return ProxyError(status, e.type or "api_error", f"upstream {s}: {e.api_message or e}",
                          e.error_code or e.type or "api_error", headers,
                          {"upstream_status": s, "request_id": e.request_id})
    return ProxyError(500, "proxy_error", f"{type(e).__name__}: {e}")


def retry_after_s(e):
    resp = getattr(e, "response", None)
    raw = resp.headers.get("retry-after") if resp is not None else None
    try:
        return float(raw) if raw is not None else None
    except ValueError:
        return None


# --- the proxy

@dataclass
class Plan:
    client: str
    requested_model: str
    model: str
    effort: object
    max_tokens: int
    downgraded: object
    kwargs: dict
    timeout_s: float
    retries: int
    keepalive: dict
    n_messages: int
    repair: bool = False
    on_refusal: object = None                       # kwargs for one more try on the client's refusal_fallback
    after_refusal: object = None                    # set on that try: the model that declined
    client_gone: bool = False


class NoKey(RuntimeError):
    pass


def resolve_key():
    """(key, where it came from). Never logs the key."""
    k = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if k:
        return k, "env ANTHROPIC_API_KEY"
    named = os.environ.get("ANTHROPIC_KEY_FILE")
    files = [Path(os.path.expanduser(named))] if named else list(KEY_FILES)
    for p in files:
        try:
            k = p.read_text(encoding="utf-8").strip()
        except OSError:
            if named:
                raise NoKey(f"[key] ANTHROPIC_KEY_FILE names {p}, which cannot be read")
            continue
        if not k:
            continue
        if not p.name.endswith(".key"):
            log(f"[key] warning: using {p}; forged tools can open files whose names do not end in .key. "
                f"Copy it to {KEY_FILES[0]} (chmod 600) and remove this one.")
        if p.stat().st_mode & 0o077:
            log(f"[key] warning: {p} is readable by other users; chmod 600 it")
        return k, str(p)
    raise NoKey("[key] no Anthropic key: set ANTHROPIC_API_KEY or ANTHROPIC_KEY_FILE, or write "
                f"{KEY_FILES[0]} (mode 600)")


def anthropic_client():
    key, where = resolve_key()
    log(f"[key] Anthropic key from {where}")
    return _sdk().Anthropic(api_key=key, max_retries=0)


class Proxy:
    def __init__(self, config_path=DEFAULT_CONFIG, client_factory=None, clock=time.time, sleep=time.sleep):
        self.config = Config(config_path)
        cfg = self.config.get()
        self.ledger, self.tokens = Ledger(cfg["ledger"]), Tokens(cfg["tokens_file"])
        self.client_factory = client_factory or anthropic_client
        self.clock, self.sleep = clock, sleep
        self._client, self._client_lock = None, threading.Lock()
        self.active, self._active_lock = 0, threading.Lock()
        self.no_fallback = set()                    # models whose fallbacks the API refused (beta not enabled)
        self.started = time.time()

    def settings(self):
        cfg = self.config.get()
        if cfg["ledger"] != self.ledger.path:
            self.ledger = Ledger(cfg["ledger"])
        if cfg["tokens_file"] != self.tokens.path:
            self.tokens = Tokens(cfg["tokens_file"])
        return cfg

    def client(self):
        with self._client_lock:
            if self._client is None:
                self._client = self.client_factory()
            return self._client

    def authenticate(self, header):
        self.settings()
        return self.tokens.client_for(header)

    # budget

    def decide(self, cfg, client, cc, base, now, rows=None):
        """(model, why, refuse) for one call of client under the budget."""
        rows = self.ledger.snapshot() if rows is None else rows
        b, down = cfg["budget"], cfg["budget"]["downgrade_model"]
        win = windows(now, cfg["tz"])
        g, mine = spend(rows, win), spend(rows, win, client)

        def lower(why):
            if not down:
                return None, f"{why} (no downgrade_model)", True
            return down, (why if down != base else None), False

        if b["total_usd"] is not None and g["total"] >= b["total_usd"]:
            why = f"budget exhausted: {g['total']:.2f} of {b['total_usd']:.2f} USD spent"
            return (None, why, True) if b["on_total_exhausted"] == "refuse" else lower(why)
        for key, label in (("total_usd", "total"), ("daily_usd", "today"), ("hourly_usd", "hour")):
            cap = cc.get(key)
            if cap is not None and mine[label] >= cap:
                why = f"client {client} {label} cap: {mine[label]:.2f} of {cap:.2f} USD"
                return (None, why, True) if cc["on_cap"] == "refuse" else lower(why)
        if b["daily_usd"] is not None and g["today"] >= b["daily_usd"]:
            return lower(f"daily cap: {g['today']:.2f} of {b['daily_usd']:.2f} USD today")
        if b["hourly_usd"] is not None and g["hour"] >= b["hourly_usd"]:
            return lower(f"hourly cap: {g['hour']:.2f} of {b['hourly_usd']:.2f} USD this hour")
        return base, None, False

    def entry(self, cfg, plan_or_client, now, **fields):
        client = plan_or_client.client if isinstance(plan_or_client, Plan) else plan_or_client
        e = {"ts": round(now, 3), "time": datetime.fromtimestamp(now, cfg["tz"]).isoformat(timespec="seconds"),
             "client": client}
        if isinstance(plan_or_client, Plan):
            p = plan_or_client
            e.update({"model": p.model, "requested_model": p.requested_model, "effort": p.effort,
                      "downgraded": p.downgraded, "max_tokens": p.max_tokens, "messages": p.n_messages})
        e.update(fields)
        return e

    # one call

    def prepare(self, client, body):
        """Check, convert and budget one request. Raises ProxyError for anything answered without the model."""
        cfg = self.settings()
        if not isinstance(body, dict):
            raise ProxyError(400, "invalid_request_error", "the request body must be a JSON object")
        cc = cfg["clients"].get(client)
        if cc is None:
            raise ProxyError(403, "permission_error", f"client {client!r} has no entry under clients in llm.json")
        if body.get("stream"):
            raise ProxyError(400, "invalid_request_error", "stream is not supported by this proxy (send stream: false)")
        if body.get("tools") or body.get("functions"):
            raise ProxyError(400, "invalid_request_error", "tools are not supported by this proxy")
        if body.get("n") not in (None, 1):
            raise ProxyError(400, "invalid_request_error", "n must be 1")
        requested = str(body.get("model") or "")
        base = cc["model"] or (requested if requested.startswith("claude-") else None)
        if not base:
            raise ProxyError(400, "invalid_request_error", f"model {requested!r} is not allowed: client {client!r} "
                             "names no model and the request's is not a claude-* id", "model_not_allowed")
        system, messages = convert(body.get("messages"), cc["cache"], cc["cache_ttl"], cc["system_suffix"],
                                   cc["system_replace"])
        max_tokens = cc["max_tokens"] or caller_max_tokens(body)
        now = self.clock()
        model, why, refuse = self.decide(cfg, client, cc, base, now)
        if refuse:
            self.ledger.append(self.entry(cfg, client, now, model=None, requested_model=requested, status="refused",
                                          http_status=429, error=why, cost_usd=0))
            log(f"[budget] {client}: refused ({why})")
            raise ProxyError(429, "budget_exhausted", why, "budget_exhausted")
        common = {"max_tokens": max_tokens, "messages": messages}
        if system:
            common["system"] = system
        if cc["cache"]:
            common["cache_control"] = cache_marker(cc["cache_ttl"])     # automatic: the growing tail
        stops = stop_sequences(list(cc["stop"]) + stop_sequences(body.get("stop")))
        if stops:
            common["stop_sequences"] = stops
        kwargs = dict(common, **self.model_kwargs(cfg, cc, model))
        rf = cc["refusal_fallback"]
        return Plan(client=client, requested_model=requested, model=model,
                    effort=(kwargs.get("output_config") or {}).get("effort"), max_tokens=max_tokens,
                    downgraded=why, kwargs=kwargs, timeout_s=cc["timeout_s"], retries=cfg["retries"],
                    keepalive=dict(cfg["keepalive"]), n_messages=len(messages), repair=cc["repair"],
                    on_refusal=dict(common, **self.model_kwargs(cfg, cc, rf)) if rf and rf != model else None)

    def model_kwargs(self, cfg, cc, model):
        """The parts of a call that depend on the model: effort, thinking, server-side fallback."""
        kw = {"model": model}
        effort = cc["effort"] if cc["effort"] and supports_effort(model) else None
        if effort:
            kw["output_config"] = {"effort": effort}
        thinking = thinking_for(cc["thinking"], model, effort)
        if thinking:
            kw["thinking"] = thinking
        fb = cfg["fallbacks"].get(model)
        if fb and model not in self.no_fallback:
            kw["betas"], kw["fallbacks"] = [FALLBACK_BETA], fb
        return kw

    def retry_wait(self, e, attempt, cfg):
        """Seconds to wait before one more attempt, or None when the error is not worth another try."""
        sdk = _sdk()
        if isinstance(e, sdk.APITimeoutError):
            return None                             # the time is already spent
        if isinstance(e, sdk.APIConnectionError):
            return cfg["retry_backoff_s"]
        if isinstance(e, sdk.APIStatusError):
            resp = getattr(e, "response", None)
            should = str(resp.headers.get("x-should-retry") or "").lower() if resp is not None else ""
            if should == "false":                   # the API says another try will not help (the SDK obeys it too)
                return None
            if e.status_code == 429:                # a spend-cap 429 carries no retry-after and does not pass
                return None if "spend_limit" in str(e.error_code or "") else retry_after_s(e)
            if e.status_code >= 500 or e.status_code in (408, 409) or should == "true":
                ra = retry_after_s(e)
                return ra if ra is not None else cfg["retry_backoff_s"] * attempt
        return None

    def execute(self, plan):
        """Run a prepared call: (status, OpenAI JSON, headers). Writes one ledger line per answer or failure (two
        when a refusal is tried again on the client's refusal_fallback)."""
        cfg = self.settings()
        sdk = _sdk()
        t0 = time.monotonic()
        deadline = t0 + plan.timeout_s
        attempt, resp, err = 0, None, None
        with self._active_lock:
            self.active += 1
        try:
            client = self.client()
            while True:
                attempt += 1
                try:
                    resp = client.beta.messages.create(**plan.kwargs, timeout=max(5.0, deadline - time.monotonic()))
                    break
                except Exception as e:              # every failure is answered and written down below
                    if (isinstance(e, sdk.BadRequestError) and "fallbacks" in plan.kwargs
                            and ("fallback" in str(e).lower() or "anthropic-beta" in str(e).lower())):
                        log(f"[upstream] {plan.model}: server-side fallback refused ({e.api_message}); "
                            "calling without it from now on")
                        self.no_fallback.add(plan.model)
                        plan.kwargs.pop("fallbacks", None)
                        plan.kwargs.pop("betas", None)
                        continue
                    wait = self.retry_wait(e, attempt, cfg) if attempt <= plan.retries else None
                    if wait is not None and wait <= cfg["retry_max_wait_s"] and \
                            deadline - time.monotonic() - wait > 20:
                        log(f"[upstream] {plan.client}: {type(e).__name__}; retrying in {wait:.1f} s")
                        self.sleep(wait)
                        continue
                    err = e
                    break
        except Exception as e:                      # e.g. no key: answered like an upstream failure
            err = err or e
        finally:
            with self._active_lock:
                self.active -= 1
        latency = time.monotonic() - t0
        now = self.clock()
        if resp is not None:
            out = self.answered(cfg, plan, resp, attempt, latency, now)
            left = deadline - time.monotonic()
            if resp.stop_reason == "refusal" and plan.on_refusal and left > 20:
                # A declined step is a wasted kit step. Server-side fallback does not retry every category
                # (reasoning_extraction is never retried), so the client may name a model to try this step on once.
                sd = getattr(resp, "stop_details", None)
                log(f"[refusal] {plan.client}: {plan.model} declined ({getattr(sd, 'category', None)}); "
                    f"asking {plan.on_refusal['model']}")
                again = Plan(client=plan.client, requested_model=plan.requested_model, model=plan.on_refusal["model"],
                             effort=(plan.on_refusal.get("output_config") or {}).get("effort"),
                             max_tokens=plan.max_tokens, downgraded=plan.downgraded, kwargs=plan.on_refusal,
                             timeout_s=left, retries=0, keepalive=plan.keepalive, n_messages=plan.n_messages,
                             repair=plan.repair, after_refusal=plan.model)
                second = self.execute(again)
                return second if second[0] == 200 else out
            return out
        pe = map_upstream_error(err)
        self.ledger.append(self.entry(cfg, plan, now, status="error", http_status=pe.status, error=pe.type,
                                      upstream_status=pe.extra.get("upstream_status"), attempts=attempt,
                                      latency_s=round(latency, 2), cost_usd=0,
                                      **({"client_gone": True} if plan.client_gone else {})))
        log(f"[call] {plan.client} {plan.model}/{plan.effort or '-'} -> {pe.status} {pe.type}: {pe.message[:200]} "
            f"({latency:.1f} s, {attempt} attempt{'s' if attempt > 1 else ''})")
        return pe.status, pe.body(), pe.headers

    def answered(self, cfg, plan, resp, attempt, latency, now):
        parts, fell_back = usage_parts(resp, plan.model)
        tok = {k: sum(t[k] for _, t in parts) for k in ("input_tokens", "cache_creation_input_tokens",
                                                         "cache_read_input_tokens", "output_tokens")}
        cost = sum(cost_of(cfg["prices"], m, t) for m, t in parts)
        unknown = sorted({m for m, _ in parts if price_for(cfg["prices"], m).get("unknown")})
        details = getattr(resp.usage, "output_tokens_details", None)
        thinking = getattr(details, "thinking_tokens", None) if details is not None else None
        text = "".join(getattr(b, "text", "") or "" for b in (resp.content or []) if getattr(b, "type", "") == "text")
        stop = resp.stop_reason
        finish = FINISH.get(stop, "stop")
        served = getattr(resp, "model", None) or plan.model
        sd = getattr(resp, "stop_details", None)
        category = getattr(sd, "category", None) if sd is not None else None
        partial = 0
        if stop == "refusal" and text:              # a decline after some output: the docs say discard that part
            partial, text = len(text), ""
        repaired = None
        if plan.repair and stop != "refusal":
            text, repaired = repair(text, stop)
        empty = stop != "refusal" and not text.strip()  # e.g. all of max_tokens spent thinking: the kit loses the step
        self.ledger.append(self.entry(
            cfg, plan, now, model=served, **({"planned_model": plan.model} if served != plan.model else {}),
            input_tokens=tok["input_tokens"], cache_creation_input_tokens=tok["cache_creation_input_tokens"],
            cache_read_input_tokens=tok["cache_read_input_tokens"], output_tokens=tok["output_tokens"],
            thinking_tokens=thinking, cost_usd=round(cost, 6), latency_s=round(latency, 2),
            status="refusal" if stop == "refusal" else "ok", stop_reason=stop, http_status=200, attempts=attempt,
            fallback=fell_back, request_id=getattr(resp, "_request_id", None),
            **({"repaired": repaired} if repaired else {}),
            **({"empty_answer": True} if empty else {}),
            **({"after_refusal_of": plan.after_refusal} if plan.after_refusal else {}),
            **({"refusal_category": category} if stop == "refusal" else {}),
            **({"refusal_discarded_chars": partial} if partial else {}),
            **({"unknown_price_models": unknown} if unknown else {}),
            **({"client_gone": True} if plan.client_gone else {})))
        log(f"[call] {plan.client} {served}/{plan.effort or '-'} msgs={plan.n_messages} in={tok['input_tokens']} "
            f"cw={tok['cache_creation_input_tokens']} cr={tok['cache_read_input_tokens']} out={tok['output_tokens']}"
            f"{f' (thinking {thinking})' if thinking else ''} ${cost:.4f} {latency:.1f}s {stop}"
            f"{' fallback' if fell_back else ''}{f' repaired: {repaired}' if repaired else ''}"
            f"{' EMPTY ANSWER' if empty else ''}{f' (discarded {partial} chars before the decline)' if partial else ''}"
            f"{f' downgraded: {plan.downgraded}' if plan.downgraded else ''}")
        prompt = tok["input_tokens"] + tok["cache_creation_input_tokens"] + tok["cache_read_input_tokens"]
        message = {"role": "assistant", "content": text}
        if stop == "refusal":
            message["refusal"] = category or "refused"
        body = {
            "id": "chatcmpl-" + str(getattr(resp, "id", "") or secrets.token_hex(8)),
            "object": "chat.completion", "created": int(now), "model": served,
            "choices": [{"index": 0, "message": message, "logprobs": None, "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": tok["output_tokens"],
                      "total_tokens": prompt + tok["output_tokens"],
                      "prompt_tokens_details": {"cached_tokens": tok["cache_read_input_tokens"]},
                      "completion_tokens_details": {"reasoning_tokens": thinking or 0},
                      "input_tokens": tok["input_tokens"],
                      "cache_creation_input_tokens": tok["cache_creation_input_tokens"],
                      "cache_read_input_tokens": tok["cache_read_input_tokens"], "cost_usd": round(cost, 6)},
            "x_proxy": {"client": plan.client, "effort": plan.effort, "downgraded": plan.downgraded,
                        "stop_reason": stop, "fallback": fell_back, "attempts": attempt, "repaired": repaired,
                        "after_refusal_of": plan.after_refusal, "latency_s": round(latency, 2)},
        }
        return 200, body, {}

    # reports

    def health(self):
        cfg = self.settings()
        return {"ok": True, "version": VERSION, "active_calls": self.active, "config_version": self.config.version,
                "clients": sorted(cfg["clients"]), "uptime_s": int(time.time() - self.started)}

    def models_list(self):
        cfg = self.settings()
        ids = set(cfg["prices"]) | {c["model"] for c in cfg["clients"].values() if c["model"]}
        return {"object": "list", "data": [{"id": m, "object": "model", "owned_by": "anthropic"} for m in sorted(ids)]}

    def budget_summary(self):
        cfg = self.settings()
        now, rows = self.clock(), self.ledger.snapshot()
        win = windows(now, cfg["tz"])
        (d0, d1), (h0, h1) = win
        g, b = spend(rows, win), cfg["budget"]
        by_model, by_client = {}, {}
        for r in rows:
            today, hour = d0 <= r["ts"] < d1, h0 <= r["ts"] < h1
            for key, table in ((r["model"] or "(none)", by_model), (r["client"] or "(none)", by_client)):
                a = table.setdefault(key, {"total_usd": 0.0, "today_usd": 0.0, "hour_usd": 0.0, "calls": 0,
                                           "calls_today": 0, "input_tokens": 0, "cache_creation_input_tokens": 0,
                                           "cache_read_input_tokens": 0, "output_tokens": 0})
                a["total_usd"] += r["cost"]
                a["calls"] += 1
                a["input_tokens"] += r["in"]
                a["cache_creation_input_tokens"] += r["cw"]
                a["cache_read_input_tokens"] += r["cr"]
                a["output_tokens"] += r["out"]
                if today:
                    a["today_usd"] += r["cost"]
                    a["calls_today"] += 1
                if hour:
                    a["hour_usd"] += r["cost"]
        for table in (by_model, by_client):
            for a in table.values():
                prompt = a["input_tokens"] + a["cache_creation_input_tokens"] + a["cache_read_input_tokens"]
                a["cache_read_share"] = round(a["cache_read_input_tokens"] / prompt, 3) if prompt else None
                for k in ("total_usd", "today_usd", "hour_usd"):
                    a[k] = round(a[k], 4)
        models = {}
        for c, cc in cfg["clients"].items():
            m, why, refuse = self.decide(cfg, c, cc, cc["model"] or "(the request's model)", now, rows)
            models[c] = f"refused: {why}" if refuse else m
        caps = {k: b[k] for k in ("total_usd", "daily_usd", "hourly_usd")}

        def left(cap, used):
            return None if cap is None else round(max(0.0, cap - used), 4)
        if b["total_usd"] is not None and g["total"] >= b["total_usd"]:
            state = "exhausted" if b["on_total_exhausted"] == "refuse" else "downgraded (total)"
        elif b["daily_usd"] is not None and g["today"] >= b["daily_usd"]:
            state = "downgraded (daily cap)"
        elif b["hourly_usd"] is not None and g["hour"] >= b["hourly_usd"]:
            state = "downgraded (hourly cap)"
        else:
            state = "normal"
        return {"now": datetime.fromtimestamp(now, cfg["tz"]).isoformat(timespec="seconds"),
                "day_tz": cfg["day_tz"], "state": state,
                "today_usd": round(g["today"], 4), "hour_usd": round(g["hour"], 4), "total_usd": round(g["total"], 4),
                "caps": caps, "downgrade_model": b["downgrade_model"], "on_total_exhausted": b["on_total_exhausted"],
                "remaining": {"total_usd": left(caps["total_usd"], g["total"]),
                              "today_usd": left(caps["daily_usd"], g["today"]),
                              "hour_usd": left(caps["hourly_usd"], g["hour"])},
                "models": models, "by_model": by_model, "by_client": by_client,
                "calls": len(rows), "ledger": str(self.ledger.path), "config_version": self.config.version}


# --- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = VERSION
    sys_version = ""
    timeout = 120                                   # reading a request; answers have their own pace

    def log_request(self, code="-", size="-"):      # one line per call comes from the proxy itself
        pass

    def log_message(self, fmt, *args):
        log("[http] " + (fmt % args))

    def send_json(self, status, payload, headers=None):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def route(self):
        return urlsplit(self.path).path.rstrip("/") or "/"

    def do_GET(self):
        p, path = self.server.proxy, self.route()
        if path == "/healthz":
            return self.send_json(200, p.health())
        if path in ("/budget", "/v1/budget"):
            return self.send_json(200, p.budget_summary())
        if path in ("/v1/models", "/models"):
            return self.send_json(200, p.models_list())
        self.send_json(404, error_body(404, "not_found", f"no route {path}"))

    def do_POST(self):
        p, path = self.server.proxy, self.route()
        if path not in ("/v1/chat/completions", "/chat/completions"):
            return self.send_json(404, error_body(404, "not_found", f"no route {path}"))
        try:
            client = p.authenticate(self.headers.get("Authorization"))
        except Exception as e:                      # whatever went wrong, the caller still gets an answer
            log(f"[tokens] cannot check the token: {type(e).__name__}: {e}")
            client = None
        if client is None:
            return self.send_json(401, error_body(401, "authentication_error", "unknown or missing proxy token "
                                                  "(Authorization: Bearer <token from `llm_proxy.py token <client>`>)",
                                                  "invalid_api_key"), {"WWW-Authenticate": 'Bearer realm="llm-proxy"'})
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            n = 0
        if n <= 0:
            return self.send_json(411, error_body(411, "invalid_request_error", "a JSON body with Content-Length"))
        if n > MAX_BODY:
            return self.send_json(413, error_body(413, "request_too_large", f"the body is over {MAX_BODY} bytes"))
        try:
            body = json.loads(self.rfile.read(n))
        except (ValueError, RecursionError):        # RecursionError: nesting too deep for the parser
            return self.send_json(400, error_body(400, "invalid_request_error", "the body is not valid JSON"))
        try:
            plan = p.prepare(client, body)
        except ProxyError as e:
            return self.send_json(e.status, e.body(), e.headers)
        except Exception as e:                      # a proxy bug: still answer in JSON instead of dropping the line
            log(f"[proxy] {client}: request not prepared: {type(e).__name__}: {e}")
            return self.send_json(500, error_body(500, "proxy_error", f"{type(e).__name__}: {e}"[:300]))
        self.answer(plan)

    def answer(self, plan):
        """Run the call; past keepalive.after_s, commit to 200 and keep the socket busy with spaces."""
        p, box, done = self.server.proxy, {}, threading.Event()

        def work():
            try:
                box["out"] = p.execute(plan)
            except BaseException as e:              # never leave the caller waiting on a dead worker
                box["out"] = (500, error_body(500, "proxy_error", f"{type(e).__name__}: {e}"), {})
            finally:
                done.set()
        threading.Thread(target=work, name=f"call-{plan.client}", daemon=True).start()
        if done.wait(plan.keepalive["after_s"]):
            status, payload, headers = box["out"]
            return self.send_json(status, payload, headers)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Proxy-Keepalive", "whitespace")
            self.end_headers()
            self.wfile.write(b" ")
            while not done.wait(plan.keepalive["every_s"]):
                self.wfile.write(b" ")
            status, payload, headers = box["out"]
            self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            plan.client_gone = True                 # the worker still finishes and writes its ledger line
            log(f"[http] {plan.client} hung up before its answer was ready")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64


def make_server(proxy, host="127.0.0.1", port=8790):
    if host not in ("127.0.0.1", "localhost"):
        raise SystemExit("[proxy] binds 127.0.0.1 only")
    srv = Server(("127.0.0.1", int(port)), Handler)
    srv.proxy = proxy
    return srv


# --- command line

def cmd_serve(a):
    proxy = Proxy(a.config)
    cfg = proxy.settings()
    host, port = cfg["host"], cfg["port"]
    if a.listen:
        h, _, pt = a.listen.rpartition(":")
        host, port = h or host, int(pt)
    try:
        proxy.client()                              # find the key now, not on the first call
    except NoKey as e:
        raise SystemExit(str(e))
    if not Path(cfg["tokens_file"]).exists():
        log(f"[tokens] no token store yet at {cfg['tokens_file']}: run `llm_proxy.py token <client>`")
    unknown = sorted({c["model"] for c in cfg["clients"].values()
                      if c["model"] and price_for(cfg["prices"], c["model"]).get("unknown")})
    if unknown:
        log(f"[config] no prices for {unknown}: their calls are costed at the dearest known rates")
    srv = make_server(proxy, host, port)
    stop = threading.Event()

    def on_signal(signum, _frame):
        if not stop.is_set():
            stop.set()
            threading.Thread(target=srv.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    log(f"[proxy] {VERSION} on http://127.0.0.1:{port}/v1 (config {proxy.config.path}, ledger {cfg['ledger']})")
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        srv.server_close()
        waited = time.time()
        while proxy.active and time.time() - waited < 30:
            time.sleep(0.5)
        log(f"[proxy] stopped ({proxy.active} call(s) still running)" if proxy.active else "[proxy] stopped")


def cmd_token(a):
    try:
        cfg = normalize(json.loads(Path(a.config).read_text(encoding="utf-8")))
        path = cfg["tokens_file"]
        if a.client not in cfg["clients"]:
            sys.stderr.write(f"[token] note: {a.client!r} has no entry under clients in {a.config}; "
                             "its calls get 403 until it does\n")
    except (OSError, ValueError) as e:
        sys.stderr.write(f"[token] {a.config} unusable ({e}); using {DEFAULTS['tokens_file']}\n")
        path = Path(DEFAULTS["tokens_file"])
    print(ensure_token(path, a.client))


def cmd_budget(a):
    print(json.dumps(Proxy(a.config).budget_summary(), ensure_ascii=False, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(description="OpenAI-compatible proxy to Anthropic for the Round 4 kit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the proxy on 127.0.0.1")
    s.add_argument("--config", default=str(DEFAULT_CONFIG))
    s.add_argument("--listen", help="127.0.0.1:<port>, overriding llm.json")
    t = sub.add_parser("token", help="print a client's local bearer token (created if missing)")
    t.add_argument("client")
    t.add_argument("--config", default=str(DEFAULT_CONFIG))
    b = sub.add_parser("budget", help="print the spend summary from the ledger")
    b.add_argument("--config", default=str(DEFAULT_CONFIG))
    a = ap.parse_args(argv)
    {"serve": cmd_serve, "token": cmd_token, "budget": cmd_budget}[a.cmd](a)


if __name__ == "__main__":
    main()
