"""Keep the market connection open while the model provider is rate-limiting the shop."""
import asyncio
from email.utils import parsedate_to_datetime
import io
import json
import math
import os
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit

import httpx

import agent_kit
from shop_cli_bridge import CLIENT_SECONDS


class ModelPaused(RuntimeError):
    pass


def cli_history(messages):
    """Replace old forge source listings, retaining observations and negotiation messages."""
    result = list(messages)
    for i, message in enumerate(messages[:-2]):
        text = message["content"]
        if message["role"] != "assistant" or len(text) < 2000:
            continue
        move = agent_kit.parse(text)
        if not move or move.get("action") != "forge_tool" or not isinstance(move.get("args"), dict):
            continue
        args = dict(move["args"])
        for key in ("logic", "test"):
            if key in args:
                args[key] = "(previous source omitted; see the following forge result, then use read_tool if needed)"
        result[i] = {**message, "content": json.dumps({**move, "args": args}, ensure_ascii=False)}
    return result


def retry_after(headers):
    value = headers.get("Retry-After") if headers else None
    if not value:
        return 0
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (ValueError, TypeError, OverflowError, OSError):
            return 0
    return max(0, math.ceil(seconds)) if math.isfinite(seconds) else 0


class ShopModel(agent_kit.Model):
    def __init__(self, agent, market=None, ctx=None):
        super().__init__(agent, market, ctx)
        llm = agent.get("llm") or {}
        self.key_env = llm.get("key_env") or "AGENT_LLM_KEY"
        self.reasoning_effort = llm.get("reasoning_effort")
        if self.base == "https://api.openai.com/v1" and self.key_env == "OPENAI_API_KEY":
            self.key = os.environ.get("AGENT_LLM_KEY") or os.environ.get(self.key_env)
            if not self.key or self.key == "local":
                raise SystemExit("[shop] Set OPENAI_API_KEY and clear the local AGENT_LLM_KEY override before starting.")
        self.ollama_context = None
        if self.base in ("http://127.0.0.1:11434/v1", "http://localhost:11434/v1", "http://[::1]:11434/v1"):
            self.ollama_context = llm.get("num_ctx")
            if self.ollama_context is not None and (type(self.ollama_context) is not int or self.ollama_context <= 0):
                raise ValueError("llm.num_ctx must be a positive integer")
        self.resume_at = 0.0
        self.backoff = 30
        self.paused_until_restart = False

    async def _openai_completion(self, messages, max_tokens):
        key = self.key.strip(" \t\r\n")
        if not key or not all("!" <= char <= "~" for char in key):
            self.paused_until_restart = True
            problem = "missing" if not key else "contains whitespace or non-printable/non-ASCII characters"
            agent_kit.log(f"[mind] OpenAI API key {problem}; check {self.key_env} and the "
                          "AGENT_LLM_KEY override in the launch shell, then restart")
            raise ModelPaused()
        payload = {"model": self.model, "messages": messages, "max_completion_tokens": max_tokens}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        # Mind runs in its own synchronous thread. wait_for at the call site caps
        # total wall time as well as the individual HTTP connect/read timeouts.
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(self.base + "/chat/completions", json=payload,
                                         headers={"Authorization": "Bearer " + key})
        if not response.is_success:
            raise HTTPError(str(response.url), response.status_code, response.reason_phrase,
                            response.headers, io.BytesIO(response.content[:8192]))
        return response.json()["choices"][0]["message"].get("content") or ""

    async def _ollama_completion(self, messages, max_tokens, timeout):
        # Ollama accepts the runner's context size per request on its native chat endpoint.
        payload = {"model": self.model, "messages": cli_history(messages), "stream": False,
                   "options": {"num_ctx": self.ollama_context, "num_predict": max_tokens}}
        try:
            async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
                response = await client.post(self.base.removesuffix("/v1") + "/api/chat", json=payload)
        except httpx.RequestError as exc:
            raise OSError(f"Ollama connection failed ({type(exc).__name__})") from None
        if not response.is_success:
            if response.status_code == 400 and "context" in response.text.lower():
                self.resume_at = time.monotonic() + 60
                agent_kit.log(f"[mind] Ollama rejected the context (num_ctx={self.ollama_context}); "
                              "starting a fresh run in 60s")
                raise ModelPaused()
            raise OSError(f"Ollama returned HTTP {response.status_code}")
        return response.json()["message"]["content"]

    def complete(self, messages, max_tokens=4000, timeout=None):
        if self.paused_until_restart or time.monotonic() < self.resume_at:
            raise ModelPaused()
        local_cli = self.model == "cli" and urlsplit(self.base).hostname in ("localhost", "127.0.0.1", "::1")
        if timeout is None:
            timeout = CLIENT_SECONDS if local_cli else 180
        try:
            if self.base == "https://api.openai.com/v1":
                result = asyncio.run(asyncio.wait_for(self._openai_completion(messages, max_tokens), timeout))
            elif local_cli:
                try:
                    result = asyncio.run(asyncio.wait_for(self._cli_completion(messages, max_tokens, timeout), timeout))
                except (asyncio.TimeoutError, TimeoutError, httpx.RequestError) as exc:
                    self._pause_cli(type(exc).__name__)
            elif self.ollama_context is not None:
                result = asyncio.run(asyncio.wait_for(self._ollama_completion(messages, max_tokens, timeout), timeout))
            else:
                result = super().complete(messages, max_tokens, timeout)
        except httpx.RequestError as exc:
            raise OSError(f"OpenAI connection failed ({type(exc).__name__})") from None
        except HTTPError as exc:
            if exc.code not in (400, 429):
                raise
            # Never log the raw response, request headers, prompts or API key.
            with exc:
                try:
                    body = json.loads(exc.read(8192))
                except (ValueError, OSError):
                    body = None
                error = body.get("error") if isinstance(body, dict) else None
                wait = retry_after(exc.headers)
            if exc.code == 400:
                error = error if isinstance(error, dict) else {}
                # Only report known API identifiers, never arbitrary provider text.
                code = error.get("code")
                if code not in ("unsupported_parameter", "unsupported_value", "model_not_found",
                                "context_length_exceeded", "invalid_value", "invalid_type",
                                "invalid_request_error", "content_policy_violation"):
                    code = "unknown"
                param = error.get("param")
                if param not in ("model", "messages", "max_tokens", "max_completion_tokens"):
                    param = "unspecified"
                self.paused_until_restart = (code == "model_not_found" or param == "model" or
                                             (code in ("unsupported_parameter", "unsupported_value")
                                              and param in ("max_tokens", "max_completion_tokens")))
                if self.paused_until_restart:
                    action = "check model configuration, then restart"
                else:
                    self.resume_at = time.monotonic() + 120
                    action = "request rejected; next run in 120s"
                agent_kit.log(f"[mind] HTTP 400 code={code} param={param}: {action}")
                raise ModelPaused() from None
            if isinstance(error, dict) and any(error.get(k) == "insufficient_quota" for k in ("code", "type")):
                self.paused_until_restart = True
                agent_kit.log("[mind] HTTP 429 insufficient_quota: check API credits and billing limits, then restart")
            else:
                wait = max(wait, self.backoff)
                self.resume_at = time.monotonic() + wait
                self.backoff = min(300, 2 * self.backoff)
                agent_kit.log(f"[mind] HTTP 429: next model request in {wait}s")
            raise ModelPaused() from None
        self.backoff = 30
        return result

    async def _cli_completion(self, messages, max_tokens, timeout):
        payload = {"model": self.model, "messages": cli_history(messages), "max_tokens": max_tokens}
        deadline = time.monotonic() + timeout
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=min(5, timeout)),
                                     trust_env=False) as client:
            for attempt in range(2):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                headers = {"X-Shop-Timeout": str(remaining - min(2, remaining * .1))}
                if self.key:
                    headers["Authorization"] = "Bearer " + self.key
                try:
                    response = await client.post(self.base + "/chat/completions", json=payload, headers=headers)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    if attempt:
                        raise
                    await asyncio.sleep(1)
                    continue
                if response.status_code != 503:
                    break
                delay = retry_after(response.headers) or 5
                if attempt or time.monotonic() + delay >= deadline:
                    self._pause_cli("HTTP 503", delay)
                await asyncio.sleep(delay)
        if response.status_code in (429, 502, 504):
            self._pause_cli(f"HTTP {response.status_code}", retry_after(response.headers))
        if not response.is_success:
            raise OSError(f"local CLI bridge returned HTTP {response.status_code}")
        return response.json()["choices"][0]["message"].get("content") or ""

    def _pause_cli(self, reason, retry=0):
        delay = max(retry, self.backoff)
        self.resume_at = time.monotonic() + delay
        self.backoff = min(300, self.backoff * 2)
        agent_kit.log(f"[mind] local CLI {reason}; next run in {delay}s")
        raise ModelPaused() from None


class ShopMind(agent_kit.Mind):
    def context(self, events):
        context = super().context([])
        if not events:
            return context
        # Reserve space for every current message first. Keep complete recent turns
        # so a long conversation cannot cut off the next buyer's offer mid-JSON.
        views = [event.view() for event in events]
        histories = [v.pop("earlier_in_this_conversation", []) for v in views]
        history_budget = 4000 // len(views)
        for view, history in zip(views, histories):
            recent = []
            size = 0
            for turn in reversed(history):
                size += len(json.dumps(turn, ensure_ascii=False)) + 2
                if size > history_budget:
                    break
                recent.append(turn)
            if recent:
                view["earlier_in_this_conversation"] = recent[::-1]
            if len(recent) < len(history):
                view["history_note"] = "Some older turns omitted. Ask again if a term is missing."
        return context + "\n\nMessages waiting for you (answer with reply):\n" + json.dumps(views, ensure_ascii=False)

    def run_once(self, events):
        if not self.model.paused_until_restart and time.monotonic() >= self.model.resume_at:
            try:
                return super().run_once(events)
            except ModelPaused:
                pass
        wait = 3600 if self.model.paused_until_restart else self.model.resume_at - time.monotonic()
        self.wake_at = time.time() + min(3600, max(1, wait))
        # A pending sale requires an explicit decision. Finish waiting chats without
        # approving the sale or keeping callers blocked throughout the cooldown.
        for event in list(self.pending.values()):
            if not event.done.is_set():
                event.model_unavailable = True
                self.reply({"to": event.id, "text": "상점의 모델 응답이 일시 중단되었습니다. 잠시 후 다시 문의해 주세요."})
