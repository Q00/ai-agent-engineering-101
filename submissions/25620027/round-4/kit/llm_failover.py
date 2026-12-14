# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Durable, one-way provider failover for the production loopback relay."""

from __future__ import annotations

import json
import fcntl
import re
import threading
import time
from datetime import datetime
from decimal import Decimal

from llm_relay import KEY_FIELDS, publish, read_budget_policy, require_mode, summary
from llm_transport import KST, PRICE, TERRA, Budget, Relay, api_key, prepare, rows
from run_kit import atomic_text
from deep_review import REVIEW_BRIEF, WEEK1_BRIEF
from opening_compact import EXTRACT_SYSTEM, SONNET_FORGE_FORMAT

ANTHROPIC_LIMIT = Decimal(4)
ROUTED_SONNET = "claude-sonnet-5"
SOL_ONLY_FORGE_FROM = 1795585620
SOL_ONLY_FORGE_UNTIL = 1795618800
ROUTED_BACKUP = "claude-haiku-4-5"
SOL = "gpt-6.2-sol"
MINI = "gpt-5-mini"
OPERATING_MODELS = (MINI, TERRA)
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"
WORLD = "You are an autonomous agent in a live market"
TICKET = re.compile(r'^Reviewed one-shot retry: ([a-z0-9_]{2,41}) ([0-9]{10})$',re.M)


class PromotionStore:
    """Consume one scoped retry before touching the provider."""
    def __init__(self,path,clock=time.time):
        self.path,self.clock,self.lock=path,clock,threading.Lock()

    def consume(self,tool,until):
        now=self.clock()
        if not 0<until-now<=600:return False
        marker=f"{tool}:{until}"
        with self.lock:
            try:state=json.loads(self.path.read_bytes())
            except (OSError,ValueError):state={}
            state={k:v for k,v in state.items() if v>now}
            if marker in state:return False
            state[marker]=until
            atomic_text(self.path,json.dumps(state)+"\n")
            return True


class Breaker:
    def __init__(self, path, generation, replacement, clock=time.time):
        self.path = path
        self.generation = generation
        self.replacement = replacement
        self.clock = clock
        self.lock = threading.Lock()
        data = {}
        if path.exists():
            require_mode(path, 0o600)
            data = json.loads(path.read_bytes())
        self.data = data if data.get("generation") == generation else {
            "generation": generation, "streak": [], "failure": None,
        }

    @property
    def failed(self):
        with self.lock:
            return self.data["failure"]

    def record(self, status, code):
        with self.lock:
            if self.data["failure"] is not None:
                return
            at = self.clock()
            signal = None
            before = self.data["streak"]
            if code == "balance_below_five":
                signal = "OpenAI 관측 잔액 추정 $5 미만"
            elif status == 401 or code in {"insufficient_quota", "invalid_api_key"}:
                signal = "401" if status == 401 else code
            elif 500 <= status < 600 and code not in {"rate_limit_exceeded", "budget_limit"}:
                self.data["streak"] = [x for x in before if at - 300 <= x <= at] + [at]
                if len(self.data["streak"]) >= 3:
                    signal = "5분 내 서버 오류·시간 초과 3회"
            else:
                self.data["streak"] = []
            if signal:
                stamp = datetime.fromtimestamp(at, KST).isoformat(timespec="seconds")
                self.data["failure"] = {
                    "at": at, "reason": signal, "model": self.replacement,
                    "notice": (
                        f"[주인 알림] OpenAI 자동 예비 전환 · {signal} · "
                        f"{stamp} · {self.replacement}"
                    ),
                }
            if signal or before != self.data["streak"]:
                atomic_text(self.path, json.dumps(self.data) + "\n")


class RoutingRelay(Relay):
    def __init__(
        self, provider, model, backends, breaker, projection, token, port,
        *, retry_delay=2, wait=time.sleep, monotonic=time.monotonic, role_routing=False, balance=None,
    ):
        self.primary = provider
        self.backends = backends
        self.breaker = breaker
        self.projection = projection
        self.retry_delay = retry_delay
        self.wait = wait
        self.monotonic = monotonic
        self.projection_lock = threading.Lock()
        self.blocked_dates = {}
        self.promotions = PromotionStore(breaker.path.with_name("forge-promotions.json"),breaker.clock)
        self.world_notice=None
        self.role_routing=role_routing
        self.balance=balance
        for key, backend in backends.items():
            backend.on_event = lambda row, key=key: self.update_projection(key, row)
        self.update_projection()
        super().__init__(
            key="", budget=backends[provider].budget, events=None, run_id="r4",
            anthropic=provider == "anthropic", model=model, token=token, port=port,
        )

    def update_projection(self, provider=None, row=None):
        with self.projection_lock:
            now = self.breaker.clock()
            snapshot = {}
            for key, backend in self.backends.items():
                with backend.budget.lock:
                    backend.budget.refresh()
                    snapshot[key] = summary(backend.budget.path, now, backend.budget.ceiling)
            if row and row["event"] == "blocked":
                self.blocked_dates[provider] = snapshot[provider]["date"]
            for key, s in snapshot.items():
                s["blocked"] |= self.blocked_dates.get(key) == s["date"]
            failure = self.breaker.failed
            active = "anthropic" if failure else self.primary
            data = {
                **snapshot[active], "provider": active, "providers": snapshot,
                "owner_notice": self.world_notice or (failure["notice"] if failure else None),
            }
            if self.balance:
                value=self.balance()
                if value is not None:
                    data["openai_balance_estimate_usd"]=float(value)
                    data["openai_balance_source"]="owner_observation_minus_relay_usage"
            publish(self.projection, data)

    def route_roles(self, body, send, openai):
        unavailable = (503, {"error":{"code":"provider_unavailable"}})

        def ready():
            estimate=self.balance() if self.balance else None
            if estimate is not None and estimate < Decimal(5):
                self.breaker.record(503,"balance_below_five")
            return self.breaker.failed is None

        def refused(result):
            status,payload=result
            if status!=200:return False
            return (payload.get("provider_stop_reason") == "refusal" or
                    (payload.get("choices") or [{}])[0].get("finish_reason") in {"content_filter","refusal"})

        def dedicated(role, model, base, **flags):
            metadata={"route_kind":role,**flags}
            result=send("anthropic",model,metadata)
            code=result[1].get("error",{}).get("code")
            causes = "claude_refusal" if refused(result) else None
            if not causes and role!="forge_tool":
                if code=="budget_limit":causes="claude_budget"
                elif result[0]>=500 or result[0] in (400,404):causes="claude_provider_error"
            if causes and ready():
                return openai(base,{**metadata,"route_fallback":causes})
            return result

        def standby(profile):
            result=send("anthropic",ROUTED_BACKUP,{**profile,"route_fallback":"openai_unavailable"})
            estimate=self.balance() if self.balance else None
            if refused(result) and (estimate is None or estimate>=Decimal(5)):
                return openai(self.model,{**profile,"route_fallback":"claude_refusal"})
            return result

        if self.is_world(body):
            profile={"world_loop":True}
            if ready():
                result=openai(self.model,profile)
                if self.breaker.failed is None or result[0]==200:return result
            return standby(profile)
        if self.is_product_extract(body):
            return dedicated("product_extract",HAIKU,self.model)
        if self.is_deep_review(body):
            return dedicated("deep_review",ROUTED_SONNET,SOL)
        if self.is_reviewed_forge(body) and body["model"]==SOL:
            ticket = self.promotion(body)
            if ticket:
                tool,expires=ticket
                if not self.promotions.consume(tool,expires):
                    return 409, {"error":{"code":"forge_promotion_consumed_or_expired"}}
                if not ready():return unavailable
                return openai(SOL,{"route_kind":"forge_tool","forge_promotion":True,"forge_tool":tool})
            if SOL_ONLY_FORGE_FROM<=self.breaker.clock()<SOL_ONLY_FORGE_UNTIL:
                if not ready():return unavailable
                return openai(SOL,{"route_kind":"forge_tool","sol_only_today":True})
            return dedicated("forge_tool",ROUTED_SONNET,SOL)
        if ready():
            result=openai(body["model"])
            if self.breaker.failed is None or result[0]==200:return result
        return standby({})

    @staticmethod
    def is_product_extract(body):
        messages=body.get("messages") or []
        return (len(messages)==2 and messages[0]=={"role":"system","content":EXTRACT_SYSTEM}
                and messages[1].get("role")=="user"
                and body.get("max_completion_tokens",body.get("max_tokens",0))<=220)

    def request(self, body, _reserved):
        extract=self.role_routing and self.is_product_extract(body)
        deadline = self.monotonic() + (12 if extract else 55)
        opening_forge = self.is_reviewed_forge(body)

        def send(provider, model, routing=None):
            remaining = deadline - self.monotonic()
            if remaining <= 0:
                return 504, {"error": {"code": "transport_error"}}
            encoded, reserved = prepare(
                {**body, "model": model}, anthropic=provider == "anthropic",
            )
            return self.backends[provider].request(
                encoded, reserved,
                upstream_timeout=min(remaining, 6 if extract and provider=="anthropic" else 51 if opening_forge else 28),
                **({"routing":routing} if routing else {}),
            )

        def openai(model,routing=None):
            result = send("openai", model,routing)
            status, payload = result
            code = payload.get("error", {}).get("code")
            self.breaker.record(status, code)
            if code == "rate_limit_exceeded":
                self.wait(self.retry_delay)
                result = send("openai", model,routing)
                status, payload = result
                self.breaker.record(status, payload.get("error", {}).get("code"))
            return result

        def claude(model):
            result = send("anthropic", model)
            status, payload = result
            reason = (payload.get("choices") or [{}])[0].get("finish_reason")
            if model != HAIKU or status != 200 or reason not in {"refusal", "content_filter"}:
                return result
            if self.breaker.failed is None:
                result = openai(SOL)
                if self.breaker.failed is None:
                    return result
            return send("anthropic", SONNET)

        try:
            if self.role_routing and self.primary=="openai":
                return self.route_roles(body,send,openai)
            if self.is_world(body):
                if self.primary=="anthropic":
                    self.world_notice=f"[주인 알림] WORLD 본 루프 Claude 호출 · {self.model}"
                    return send(self.primary,self.model,{"world_loop":True})
                return openai(self.model,{"world_loop":True})
            if self.accepts_anthropic_input(body):
                tool,expires=self.promotion(body)
                if not self.promotions.consume(tool,expires):
                    return 409, {"error":{"code":"forge_promotion_consumed_or_expired"}}
                return send("anthropic", SONNET, {"forge_promotion":True,"forge_tool":tool})
            if opening_forge and self.primary=="openai" and body["model"]==SOL:
                if self.breaker.failed is not None:
                    return 503, {"error":{"code":"provider_unavailable"}}
                return openai(SOL)
            if self.is_deep_review(body):
                if self.primary!="openai" or self.breaker.failed is not None:
                    return 503, {"error":{"code":"provider_unavailable"}}
                return openai(SOL)
            if self.primary == "openai" and self.breaker.failed is None:
                result = openai(body["model"])
                if self.breaker.failed is None or result[0] == 200:
                    return result
            return claude(self.breaker.replacement)
        finally:
            self.update_projection()

    def accepts(self, body):
        return super().accepts(body) or (
            self.primary=="openai" and (
                self.model in OPERATING_MODELS and self.is_deep_review(body)
                or self.model==TERRA and body["model"]==SOL and self.is_reviewed_forge(body)
                or self.accepts_anthropic_input(body)
            ))

    def accepts_anthropic_input(self, body):
        if self.role_routing:return False
        messages=body.get("messages")
        return (
            self.primary=="openai" and self.model in (SOL,TERRA) and body.get("model")==SONNET
            and isinstance(messages,list) and len(messages)==2
            and messages[0]=={"role":"system","content":SONNET_FORGE_FORMAT}
            and isinstance(messages[1],dict) and isinstance(messages[1].get("content"),str)
            and self.is_reviewed_forge(body)
            and self.promotion(body) is not None
        )

    @staticmethod
    def is_world(body):
        messages=body.get("messages") or []
        return bool(messages and messages[0].get("role")=="system" and
                    messages[0].get("content","").startswith(WORLD))

    @staticmethod
    def promotion(body):
        brief=body["messages"][1]["content"]
        hit=list(TICKET.finditer(brief))
        if len(hit)!=1:return None
        tool,until=hit[0].groups()
        if not re.search(r'^Name '+re.escape(tool)+r'; permission ',brief,re.M):return None
        return tool,int(until)

    @staticmethod
    def is_reviewed_forge(body):
        messages = body["messages"]
        return (
            len(messages) == 2
            and messages[0]["role"] == "system"
            and messages[1]["role"] == "user"
            and messages[1]["content"].startswith("Your entire response is one JSON forge_tool action.")
        )

    @staticmethod
    def is_deep_review(body):
        messages=body["messages"]
        return (body["model"]==SOL and body.get("max_completion_tokens",0)<=650
                and len(messages)==2 and messages[0]["role"]=="system"
                and messages[0]["content"] in (REVIEW_BRIEF, WEEK1_BRIEF)
                and messages[1]["role"]=="user" and len(messages[1]["content"].encode())<=5800)


class BalanceEstimate:
    def __init__(self,path,journal,clock=time.time):
        self.path,self.journal,self.clock=path,journal,clock

    def __call__(self):
        try:
            require_mode(self.path,0o600)
            data=json.loads(self.path.read_bytes())
            observed,amount=data["observed_at"],Decimal(str(data["usd"]))
            if type(observed) not in (int,float) or observed>self.clock() or not amount.is_finite() or amount<0:
                return None
            tracked=sum((Decimal(str(r["cost_usd"])) for r in rows(self.journal)
                         if r.get("event")=="completion" and r.get("cost_usd") is not None and r.get("ts",0)>observed),Decimal(0))
            return max(Decimal(0),amount-tracked)
        except (OSError,ValueError,KeyError,ArithmeticError):
            return None


class Backend(Relay):
    def event(self, row):
        if self.events is not None:
            super().event(row)
        self.on_event(row)


def production(args, provider, model, token, stop):
    regular, calendar = read_budget_policy(getattr(args, "budget_policy", None))
    limits = {"openai": min(args.cap, regular), "anthropic": ANTHROPIC_LIMIT}
    if args.cap < regular:
        calendar = {day: min(args.cap, ceiling) for day, ceiling in calendar.items()}
    keys = {}
    for name in limits:
        path = args.credential if name == provider and args.credential else (
            args.private / f"{name}.env"
        )
        require_mode(path, 0o600)
        keys[name] = api_key(path, KEY_FIELDS[name])
    replacement = ROUTED_BACKUP if provider == "openai" else model
    breaker = Breaker(
        args.private / "openai-failover.json", args.model_config.stat().st_mtime_ns,
        replacement,
    )
    with (args.private / "routing.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return serve(args, provider, model, token, stop, keys, limits, breaker, calendar)


def serve(args, provider, model, token, stop, keys, limits, breaker, calendar=None):
    legacy = list(rows(args.private / "usage.jsonl"))
    budgets = {}
    try:
        for name, limit in limits.items():
            journal = args.private / f"usage-{name}.jsonl"
            if not journal.exists():
                records = [
                    row for row in legacy
                    if row.get("model") and (row["model"] in PRICE) == (name == "openai")
                ]
                atomic_text(journal, "".join(json.dumps(r) + "\n" for r in records))
            budgets[name] = Budget(journal, limit, lock_name=f"{name}.lock", daily=True,
                                   calendar_limits=calendar if name == "openai" else None)
        backends = {
            name: Backend(
                key=keys[name], budget=budget, events=args.events, run_id="r4",
                anthropic=name == "anthropic", native_anthropic=name == "anthropic",
                disable_haiku_thinking=True, agent_effort="low", mini_effort="low",
                listen=False,
            )
            for name, budget in budgets.items()
        }
        relay = RoutingRelay(
            provider, model, backends, breaker, args.projection, token, args.port,
            role_routing=True,balance=BalanceEstimate(args.private/"openai-balance-anchor.json",budgets["openai"].path,breaker.clock),
        )
        try:
            print(relay.server.server_port, flush=True)
            while not stop.wait(30):
                relay.update_projection()
        finally:
            relay.stop()
    finally:
        for budget in budgets.values():
            budget.close()
    return 0
