"""The team's token budget: what each day costs, and the mode that keeps a two-week round inside the account's limits.

Cost is the API-equivalent USD the Claude Code CLI reports per call (total_cost_usd). On a subscription nothing is
billed, but the account's usage limits weigh calls much like this, so it is a fair common unit across models, cache
reads and cache writes.

    normal     everything on; the strategist refreshes the brief when there is new market data
    saver      over 70% of the day's budget, or Opus over its share: a brief every 90 min at most, no consults, the toolsmith
               a few times an hour, Opus at low effort
    emergency  over the day's budget: no Opus at all (Haiku stands in), and a run with nothing waiting sleeps without a
               model call unless the last real run was 30 minutes ago

R4_BUDGET_USD_DAY (default 15) and R4_OPUS_SHARE (default 0.5) set the limits. The day turns at local midnight.
"""
import json
import os
import threading
import time
from pathlib import Path

POLICY = {
    "normal": {"brief_ttl": 30 * 60, "analyst_every": 60 * 60, "consult": True, "toolsmith_per_hour": 40,
               "opus": True, "opus_effort": None, "idle_gap": None, "overseer_every": 2 * 3600},
    "saver": {"brief_ttl": 90 * 60, "analyst_every": 3 * 3600, "consult": False, "toolsmith_per_hour": 12,
              "opus": True, "opus_effort": "low", "idle_gap": None, "overseer_every": 6 * 3600},
    # Over the day's budget: only what sells and what the owner asked for, still on the strong models (the owner's
    # rule, 2026-11-26: the agents that matter keep Opus). The customer's answer, a brief every three hours, and at
    # most two tool fixes an hour with their review; no analyst, no consults, no overseer cycle.
    "emergency": {"brief_ttl": 3 * 3600, "analyst_every": None, "consult": False, "toolsmith_per_hour": 2,
                  "opus": True, "opus_effort": "low", "idle_gap": None, "overseer_every": None},
    # Far over it (STOP_AT x the budget): the weekly limit is what is being protected now. Opus off, the executors
    # on Haiku, a model call at most every 30 minutes unless a customer waits. The code keeps selling: the handler,
    # the notices and the window pilot need no model.
    "stop": {"brief_ttl": None, "analyst_every": None, "consult": False, "toolsmith_per_hour": 0,
             "opus": False, "opus_effort": None, "idle_gap": 30 * 60, "overseer_every": None},
}
STOP_AT = 1.5
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


class Budget:
    def __init__(self, path, day_usd=None, opus_share=None, clock=time.time):
        self.path, self.clock, self.lock = Path(path), clock, threading.Lock()
        self.day_usd = float(day_usd if day_usd is not None else os.environ.get("R4_BUDGET_USD_DAY", "15"))
        self.opus_share = float(opus_share if opus_share is not None else os.environ.get("R4_OPUS_SHARE", "0.5"))
        try:
            self.days = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.days = {}
        self.forges = []                                   # times of toolsmith calls, for the hourly cap

    def day(self):
        return time.strftime("%Y-%m-%d", time.localtime(self.clock()))

    def add(self, model, usage, cost_usd):
        with self.lock:
            d = self.days.setdefault(self.day(), {})
            m = d.setdefault(model, {"calls": 0, "usd": 0.0, **{k: 0 for k in TOKEN_KEYS}})
            m["calls"] += 1
            m["usd"] = round(m["usd"] + float(cost_usd or 0), 6)
            for k in TOKEN_KEYS:
                m[k] += int((usage or {}).get(k) or 0)
            for old in sorted(self.days)[:-14]:            # two weeks of history is enough
                del self.days[old]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.days, indent=1), encoding="utf-8")
            tmp.replace(self.path)

    def today(self):
        d = self.days.get(self.day(), {})
        usd = sum(m["usd"] for m in d.values())
        opus = sum(m["usd"] for k, m in d.items() if "opus" in k)
        return {"day": self.day(), "usd": round(usd, 4), "opus_usd": round(opus, 4), "budget_usd": self.day_usd,
                "models": d}

    def override(self):
        """<state>/budget.json {"day_usd": N}: the owner changes the day's budget while the gateway runs (the
        environment of a running gateway cannot be changed). Read at every decision; a bad file is ignored."""
        try:
            v = float(json.loads((self.path.parent / "budget.json").read_text(encoding="utf-8"))["day_usd"])
            if v > 0:
                self.day_usd = v
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def mode(self):
        self.override()
        t = self.today()
        if t["usd"] >= STOP_AT * self.day_usd:
            return "stop"
        if t["usd"] >= self.day_usd:
            return "emergency"
        if t["usd"] >= 0.7 * self.day_usd or t["opus_usd"] >= self.opus_share * self.day_usd:
            return "saver"
        return "normal"

    def policy(self):
        return POLICY[self.mode()]

    def may_forge(self):
        now = self.clock()
        self.forges = [t for t in self.forges if now - t < 3600]
        if len(self.forges) >= self.policy()["toolsmith_per_hour"]:
            return False
        self.forges.append(now)
        return True
