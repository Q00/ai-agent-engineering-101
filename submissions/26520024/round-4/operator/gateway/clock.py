"""The market's clock, read without touching this computer's clock or any system setting.

The market decides restock windows, quote and order lifetimes, and the join signature's age (±600 s) by its own clock.
This computer's clock may be off (on 2026-11-24 the NAS was about 406 s behind the market). We never change it: we
measure offset = market time - local time from GET /api/restock (`now`) and the HTTP Date header, and the team uses
market_now() = time.time() + offset wherever a time is compared with the market's.

    python gateway/clock.py --check [--market URL]   # prints the offset; exit 2 when it is too large to join safely
"""
import argparse
import email.utils
import json
import statistics
import sys
import threading
import time
import urllib.request

JOIN_SKEW = 600          # the market accepts a join signature this many seconds off its clock
SAFE_SKEW = 540          # refuse to start beyond this: drift during the run would break re-joins
WARN_SKEW = 5            # tell the agent about the offset from here on
REMEASURE = 600          # seconds between measurements while the gateway runs
KST = 9 * 3600


def sample(base, timeout=10, opener=urllib.request.urlopen):
    """One measurement: (offset, round trip). The market's `now` is whole seconds, so +0.5 centres it."""
    t0 = time.time()
    with opener(base.rstrip("/") + "/api/restock", timeout=timeout) as r:
        body = json.load(r)
        date = r.headers.get("date")
    t1 = time.time()
    mid = (t0 + t1) / 2
    if isinstance(body.get("now"), (int, float)):
        market = body["now"] + 0.5
    elif date:
        market = email.utils.parsedate_to_datetime(date).timestamp() + 0.5
    else:
        raise ValueError("the market answered without a time")
    return market - mid, t1 - t0


class MarketClock:
    def __init__(self, base, samples=5, opener=urllib.request.urlopen):
        self.base, self.samples, self.opener = base, samples, opener
        self.offset, self.rtt, self.measured_at, self.error = 0.0, None, None, None
        self.lock = threading.Lock()

    def measure(self):
        got = []
        for _ in range(self.samples):
            try:
                got.append(sample(self.base, opener=self.opener))
            except Exception as e:                      # keep the last good offset
                self.error = f"{type(e).__name__}: {str(e)[:120]}"
        if got:
            got.sort(key=lambda x: x[1])                # the fastest round trips are the most exact
            best = got[: max(1, len(got) // 2 + 1)]
            with self.lock:
                self.offset = statistics.median(o for o, _ in best)
                self.rtt = statistics.median(r for _, r in best)
                self.measured_at, self.error = time.time(), None
        return self.status()

    def start(self, every=REMEASURE):
        def loop():
            while True:
                time.sleep(every)
                self.measure()
        threading.Thread(target=loop, daemon=True).start()

    def now(self):
        return time.time() + self.offset

    def status(self):
        return {"offset_s": round(self.offset, 1), "rtt_s": None if self.rtt is None else round(self.rtt, 3),
                "measured_at": self.measured_at, "market_now": int(self.now()), "error": self.error}

    def line(self):
        """One line for the executor's prompt: the market time, and the kit's clock error when it matters."""
        t = int(self.now())
        s = f"[team clock] market time now: {time.strftime('%H:%M:%S', time.gmtime(t + KST))} KST (epoch {t})."
        if abs(self.offset) >= WARN_SKEW:
            side = "behind" if self.offset > 0 else "ahead of"
            s += (f" This computer's clock is {abs(self.offset):.0f} s {side} the market, so the kit's 'Time now' line "
                  f"is off by that much: compare restock windows and other market times with the market time.")
        return s


def main():
    ap = argparse.ArgumentParser(description="measure this computer's clock against the market's")
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    c = MarketClock(a.market)
    st = c.measure()
    if st["measured_at"] is None:
        print(f"[clock] could not read the market's clock: {st['error']}", flush=True)
        return 0                                       # no measurement is not a reason to stay down
    off = st["offset_s"]
    side = "behind" if off > 0 else "ahead of"
    print(f"[clock] this computer is {abs(off):.1f} s {side} the market (round trip {st['rtt_s']} s); "
          f"the team uses the market's time. System settings are not touched.", flush=True)
    if a.check and abs(off) > SAFE_SKEW:
        print(f"[clock] {abs(off):.0f} s is too close to the market's join limit ({JOIN_SKEW} s): the kit's join "
              f"signature would be refused. Ask the server's administrator to sync the clock (NTP); this script "
              f"does not change it.", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
