#!/usr/bin/env python3
"""Loopback Codex bridge with whitespace heartbeats and structured errors."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

MODEL = "gpt-5.6-terra"
EFFORT = "low"
TIMEOUT = 170
HEARTBEAT = 15
MAX_BODY = 2 * 1024 * 1024

ERROR_MESSAGES = {
    "invalid_request": "Expected a JSON request with text messages.",
    "request_too_large": "The request body is too large.",
    "not_found": "The completion endpoint was not found.",
    "overload": "Both model slots are busy.",
    "timeout": "The model CLI timed out.",
    "cli_not_found": "The model CLI is not available.",
    "cli_failed": "The model CLI failed.",
    "empty_response": "The model CLI returned no answer.",
    "internal_error": "The model bridge failed.",
}


def scripts_dir():
    """Find the shared kit in checkout, or use an explicit path for a copied bridge."""
    configured = os.environ.get("ROUND4_SCRIPTS_DIR")
    if configured:
        return Path(configured).resolve()
    for root in (*Path(__file__).resolve().parents, Path.cwd(), *Path.cwd().parents):
        candidate = root / "scripts" / "round4"
        if (candidate / "cli_model.py").is_file():
            return candidate
    raise SystemExit("Set ROUND4_SCRIPTS_DIR to the repository's scripts/round4 directory.")


class BridgeError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def error_payload(code, request_id):
    return {"error": {"code": code, "message": ERROR_MESSAGES[code], "request_id": request_id}}


def run_terra(system, prompt):
    with tempfile.TemporaryDirectory(prefix="codex-keepalive-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        last = work / "last.txt"
        cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "--color", "never",
               "-C", str(work), "-o", str(last), "-m", MODEL, "-c", f"model_reasoning_effort={EFFORT}", "-"]
        text = ((f"<instructions>\n{system}\n</instructions>\n\n" if system else "") + prompt +
                "\n\nOutput ONLY the single JSON object for your next agent move (for example action: forge_tool, reply, write_note, sleep, or one of your forged tools). Do not use Codex local shell tools; emit the JSON response directly.")
        try:
            result = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=TIMEOUT, cwd=work)
        except subprocess.TimeoutExpired:
            raise BridgeError("timeout") from None
        except FileNotFoundError:
            raise BridgeError("cli_not_found") from None
        except (OSError, UnicodeError):
            raise BridgeError("cli_failed") from None
        if result.returncode != 0:
            raise BridgeError("cli_failed")
        text = last.read_text(encoding="utf-8") if last.exists() else result.stdout
        if not text.strip():
            raise BridgeError("empty_response")
        return text


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json_headers(self, status, request_id, length=None):
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Connection", "close")
        self.send_header("X-Request-ID", request_id)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def send_json(self, status, payload, request_id):
        data = json.dumps(payload).encode()
        self.send_json_headers(status, request_id, len(data))
        self.wfile.write(data)

    def do_POST(self):
        request_id = uuid4().hex  # Never reflect an untrusted request header.
        try:
            self.complete(request_id)
        except OSError:
            # A disconnected client cannot receive a body. The worker still owns its slot.
            pass

    def complete(self, request_id):
        def reject(status, code):
            self.send_json(status, error_payload(code, request_id), request_id)

        if self.path != "/v1/chat/completions":
            return reject(404, "not_found")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or self.headers.get_all("Transfer-Encoding"):
            return reject(400, "invalid_request")
        try:
            length = int(lengths[0])
        except ValueError:
            return reject(400, "invalid_request")
        if length > MAX_BODY:
            return reject(413, "request_too_large")
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError
            body = json.loads(raw)
            messages = body.get("messages") if isinstance(body, dict) else None
            if not isinstance(messages, list) or not messages or not all(
                isinstance(m, dict) and isinstance(m.get("role"), str) and m["role"]
                and isinstance(m.get("content"), str) for m in messages
            ):
                raise ValueError
        except (ValueError, RecursionError):
            return reject(400, "invalid_request")

        system, prompt = self.server.flatten(messages)
        gate = self.server.gate
        if not gate.acquire(blocking=False):
            return reject(429, "overload")

        done = threading.Event()
        outcome = error_payload("internal_error", request_id)

        def work():
            nonlocal outcome
            try:
                text = run_terra(system, prompt)
                outcome = {"id": request_id, "object": "chat.completion", "created": int(time.time()), "model": MODEL,
                           "choices": [{"index": 0, "finish_reason": "stop",
                                        "message": {"role": "assistant", "content": text}}], "usage": {}}
            except BridgeError as exc:
                if exc.code in ERROR_MESSAGES:
                    outcome = error_payload(exc.code, request_id)
            except Exception:
                # Do not expose exception strings, CLI output, or request data.
                pass
            finally:
                gate.release()
                done.set()

        started = False
        try:
            self.send_json_headers(200, request_id)
            try:
                threading.Thread(target=work, daemon=True).start()
                started = True
            except RuntimeError:
                done.set()  # The default outcome is a sanitized error.
            while not done.wait(HEARTBEAT):
                self.wfile.write(b" ")
                self.wfile.flush()
            self.wfile.write(json.dumps(outcome).encode())
        finally:
            if not started:
                gate.release()


class BridgeServer(ThreadingHTTPServer):
    def __init__(self, address, flatten, gate):
        self.flatten, self.gate = flatten, gate
        super().__init__(address, Handler)


def main():
    sys.path.insert(0, str(scripts_dir()))
    import cli_model as cm

    with BridgeServer(("127.0.0.1", 9000), cm.flatten, cm.GATE) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
