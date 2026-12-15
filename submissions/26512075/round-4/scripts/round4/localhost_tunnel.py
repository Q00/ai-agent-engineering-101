"""Submission change: follow the rotating address of one shop-owned localhost.run session."""
import queue
import re
import subprocess
import threading
import time

import httpx
import market_kit as mk


HOST = r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:lhr\.life|localhost\.run)"
NOTICE = re.compile(rf"^(?:\d{{1,2}}:\d{{2}}:\d{{2}}\s+)?(?:tunnel )?({HOST}) (tunneled with tls termination|removed)\b", re.I)
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class LocalhostTunnel:
    def __init__(self, port):
        self.port = port
        self.proc = None
        self.url = None
        self.retry_at = 0
        self.backoff = 5
        self.register_after = 0
        self.card_misses = 0

    def close(self):
        mk.stop(self.proc)
        self.proc = None
        self.url = None

    @staticmethod
    def read_notices(stream, notices):
        with stream:
            for line in stream:
                match = NOTICE.match(ANSI.sub("", line).strip())
                if match:
                    notices.put(("https://" + match[1].lower(), match[2].lower() == "removed"))

    def reconnect(self):
        self.close()
        self.retry_at = time.monotonic() + self.backoff
        mk.log(f"[tunnel] localhost.run SSH disconnected; retrying in {self.backoff}s")
        self.backoff = min(60, self.backoff * 2)

    def poll_url(self):
        now = time.monotonic()
        if self.proc is None:
            if now < self.retry_at:
                return None
            self.notices = queue.SimpleQueue()
            self.proc = subprocess.Popen(
                ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
                 "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
                 "-R", f"80:127.0.0.1:{self.port}", "nokey@localhost.run"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors="replace", start_new_session=True,
            )
            self.since = now
            threading.Thread(target=self.read_notices, args=(self.proc.stdout, self.notices), daemon=True).start()
        if self.proc.poll() is not None:
            self.reconnect()
            return None
        while True:
            try:
                url, removed = self.notices.get_nowait()
            except queue.Empty:
                break
            if not removed:
                self.url = url
                self.backoff = 5
            elif self.url == url:
                self.url = None
                self.since = now
        if self.url is None and now - self.since >= 90:
            self.reconnect()
        return self.url

    def maintain(self, public, ctx, roles, market, name, keys, heartbeat=False, startup=False):
        url = self.poll_url()
        if url != public[0]:
            public[0] = url  # The agent card must advertise its new interface during verification.
            ctx["shop_url"] = None
            self.register_after = 0
            self.card_misses = 0
        if not url or time.monotonic() < self.register_after:
            return False
        if ctx.get("shop_url") == url and not heartbeat and not self.register_after:
            return True
        try:
            r = httpx.get(url + "/.well-known/agent-card.json", timeout=10)
            r.raise_for_status()
            card = r.json()
            wallets = card.get("wallets") if isinstance(card, dict) else None
            valid = isinstance(wallets, dict) and all(wallets.get(role) == ctx["addresses"][role] for role in roles)
        except (httpx.HTTPError, ValueError):
            valid = False
        if self.poll_url() != url:
            return False
        if not valid:
            self.card_misses += 1
            mk.log(f"[tunnel] shop card not verified at {url} (check {self.card_misses}/3)")
            if self.card_misses >= 3:
                self.reconnect()
                public[0] = ctx["shop_url"] = None
            self.register_after = time.monotonic() + 15
            return False
        self.card_misses = 0
        for role in roles:
            try:
                market.join(role, name, keys[role], url, tries=2)
                ctx["tokens"][role] = market.token[role]
                mk.log(f"[tunnel] localhost.run registered {role} at {url}")
            except SystemExit as exc:
                if startup and re.search(r"failed: 4\d\d\b", str(exc)) and not any(
                    err in str(exc).lower() for err in ("agent card", "failed: 429")
                ):
                    raise
                mk.log(str(exc))
                self.register_after = time.monotonic() + 30
                return False
        ctx["shop_url"] = url
        self.register_after = 0
        return True
