"""Open a shop Quick Tunnel and hand its running child back to the Round 4 kit."""
import os
import queue
import re
import subprocess
import threading
import time

import market_kit

PUBLIC_URL = re.compile(r"https://(?!api\.)([a-z0-9-]+)\.trycloudflare\.com(?=[\s|\"/]|$)", re.I)
HTTP_STATUS = re.compile(r"(?:status(?:[ _-]?code)?|http(?:/\d(?:\.\d)?)?)\D{0,10}([45]\d\d)\b", re.I)
URL_WAIT_SECONDS = 90


def failure_reason(line):
    """Keep diagnostics useful without logging raw provider responses or credentials."""
    msg = line.lower()
    status = HTTP_STATUS.search(line)
    if "too many requests" in msg or re.search(r"\b(?:429|1015)\b", msg):
        return "Cloudflare rate limit; wait before starting another tunnel", False
    if status:
        code = int(status[1])
        return f"Cloudflare HTTP {code}", code >= 500
    if "no such host" in msg or "temporary failure in name resolution" in msg:
        return "Cloudflare API DNS lookup failed", True
    if "x509:" in msg or "certificate verify failed" in msg:
        return "Cloudflare API TLS certificate validation failed", False
    if any(term in msg for term in ("timeout", "timed out", "connection reset", "unexpected eof", "connection refused")):
        return "Cloudflare API connection interrupted or timed out", True
    return None


def open_tunnel(port):
    for attempt in range(2):
        started = time.monotonic()
        proc = subprocess.Popen(
            ["cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", start_new_session=os.name != "nt",
        )
        result = queue.Queue()
        try:
            threading.Thread(target=_read_output, args=(proc, result), daemon=True).start()
            try:
                url, reason, retryable = result.get(timeout=URL_WAIT_SECONDS)
            except queue.Empty:
                url, reason, retryable = None, f"no URL after {URL_WAIT_SECONDS}s", True
            if url:
                return proc, url
        except BaseException:
            market_kit.stop(proc)
            raise
        market_kit.stop(proc)
        detail = f"Quick Tunnel URL allocation: {reason} (attempt {attempt + 1}, {time.monotonic() - started:.1f}s)"
        market_kit.log(f"[tunnel] {detail}")
        if attempt or not retryable:
            raise RuntimeError(detail)
        market_kit.log("[tunnel] retrying URL allocation once in 5s")
        time.sleep(5)


def _read_output(proc, result):
    issued = False
    reason, retryable = None, True
    with proc.stdout as output:
        for line in output:
            if issued:
                continue  # Keep draining the pipe while the tunnel serves traffic.
            # cloudflared prints the allocated hostname on its own line inside a banner.
            # A diagnostic mentioning the allocation API is not a usable tunnel URL.
            match = PUBLIC_URL.search(line)
            failure = failure_reason(line)
            if failure and retryable:
                reason, retryable = failure
            if match and not failure and not re.search(r"\b(?:ERR|WRN)\b", line):
                issued = True
                result.put((match[0], None, False))
    if not issued:
        code = proc.wait()
        result.put((None, f"{reason or 'cloudflared exited before printing a URL'} (exit {code})", retryable))
