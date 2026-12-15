"""Tool-free Claude CLI adapter for the official v5.1 Model.complete interface.

Uses the user's existing CLI login. It does not import the Round 3 backend.
Only the kit executes the returned action; Claude's own tools are disabled.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time

from local_support import ROOT, run_id

MODEL = "claude-opus-5-5"
SYSTEM = ("You are the decision model inside an agent harness, not a coding assistant. "
          "The user input is a JSON object containing a chronological messages array. "
          "Follow its system message, consider its user/assistant history, and return ONLY "
          "the next assistant response: one JSON object with thought, action, args. "
          "Do not use Claude Code tools, access files, or execute actions yourself.")


def cli_environment():
    env = dict(os.environ)
    # Keep the CLI login; avoid silently switching to API billing or another provider.
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                 "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"):
        env.pop(name, None)
    return env


def single_action(text):
    """Accept commentary before ONE JSON action, never select one of several actions."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    text = text.strip()
    start = text.find('{')
    if start < 0:
        raise ValueError('No JSON action found')
    prefix = text[:start].rstrip()
    fenced = prefix.endswith('```json') or prefix.endswith('```')
    if fenced:
        prefix = prefix.rsplit('```', 1)[0]
    if len(prefix) > 2000 or any(c in prefix for c in '{}[]') or '```' in prefix:
        raise ValueError('Ambiguous text before JSON action')
    action, end = json.JSONDecoder(object_pairs_hook=unique).raw_decode(text, start)
    suffix = text[end:].strip()
    if suffix != ('```' if fenced else ''):
        raise ValueError('Expected exactly one JSON action; trailing content or multiple actions')
    if (not isinstance(action, dict) or not isinstance(action.get('thought'), str)
            or not isinstance(action.get('action'), str) or not action['action']
            or not isinstance(action.get('args'), dict)):
        raise ValueError('Expected one thought/action/args object')
    return action


def parse_result(stdout, requested=MODEL):
    if len(stdout.encode()) > 1_000_000:
        raise ValueError("CLI response exceeded the size limit")
    result = json.loads(stdout)
    if (not isinstance(result, dict) or result.get("type") != "result"
            or result.get("subtype") != "success" or result.get("is_error") is not False
            or result.get("num_turns") != 1 or result.get("permission_denials") != []
            or result.get("deferred_tool_use") is not None):
        raise ValueError("CLI did not return one successful tool-free turn")
    usage = result.get("modelUsage")
    if not isinstance(usage, dict) or len(usage) != 1:
        raise ValueError("CLI used an unexpected model; no automatic fallback")
    actual = next(iter(usage))
    if actual != requested and not (requested == "haiku" and actual.startswith("claude-haiku-")):
        raise ValueError("CLI used an unexpected model; no automatic fallback")
    detail = usage[actual]
    canonical = detail.get("canonicalModel", actual) if isinstance(detail, dict) else None
    same_model = canonical == actual or (requested == "haiku" and isinstance(canonical, str)
                  and re.fullmatch(re.escape(canonical) + r"-\d{8}", actual) is not None)
    if (not isinstance(detail, dict) or not same_model
            or type(detail.get("outputTokens")) is not int or detail["outputTokens"] <= 0):
        raise ValueError("CLI model usage could not be verified")
    text = result.get("result")
    if not isinstance(text, str):
        raise ValueError("CLI returned no response text")
    action = single_action(text)
    return json.dumps(action, ensure_ascii=False)


class ClaudeModel:
    def __init__(self, agent, market=None, ctx=None, *, root=ROOT):
        cfg = agent.get("llm", {})
        if cfg.get("backend") != "claude-cli" or cfg.get("model") not in (MODEL, "haiku"):
            raise ValueError("Expected claude-cli with claude-opus-5-5 or the Round 3 haiku profile")
        self.model = cfg["model"]
        self.effort = cfg.get("effort", "low")
        if self.effort not in ("low", "medium", "high"):
            raise ValueError("Unsupported effort")
        self.root = Path(root).resolve()
        self.health = {'state': 'ok', 'failures': 0, 'reason': None, 'retry_after': 0}
        self.feedback = None
        self.executable = shutil.which("claude")
        if not self.executable:
            raise ValueError("Claude CLI is not installed in this environment")

    def command(self):
        return [self.executable, "-p", "--model", self.model, "--effort", self.effort,
                "--tools", "", "--setting-sources", "", "--no-session-persistence",
                "--strict-mcp-config", "--disable-slash-commands", "--max-turns", "1",
                "--settings", '{"disableAllHooks":true}',
                "--output-format", "json", "--system-prompt", SYSTEM]

    def complete(self, messages, max_tokens=4000, timeout=180):
        if not messages or any(m.get("role") not in ("system", "user", "assistant")
                               or not isinstance(m.get("content"), str) for m in messages):
            raise ValueError("Invalid message history")
        if time.time() < self.health['retry_after']:
            return self.backoff_action()
        if self.feedback:
            messages = [*messages, {'role': 'user', 'content': self.feedback}]
        prompt = json.dumps({"messages": messages, "requested_output_token_limit": max_tokens}, ensure_ascii=False)
        scratch = self.root / ".local" / "cli"
        scratch.mkdir(parents=True, exist_ok=True)
        logs = self.root / "logs" / "model"
        logs.mkdir(parents=True, exist_ok=True)
        path = logs / (run_id("claude") + ".log")
        # Whole stdout/stderr is preserved; never log environment or authentication files.
        with tempfile.TemporaryDirectory(dir=scratch) as cwd, path.open("x", encoding="utf-8") as log:
            log.write("BACKEND: claude-cli; model=" + self.model + "; tools=disabled\n")
            log.write("INPUT_MESSAGES:\n" + prompt + "\n")
            log.flush()
            process = subprocess.Popen(self.command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=cwd,
                                       env=cli_environment(), start_new_session=True)
            try:
                stdout, stderr = process.communicate(prompt, timeout=timeout)
            except BaseException as error:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                stdout, stderr = process.communicate()
                log.write("INTERRUPTED\nSTDOUT:\n" + stdout + "\nSTDERR:\n" + stderr + "\n")
                if isinstance(error, subprocess.TimeoutExpired):
                    return self.failed('timeout', path)
                raise
            log.write(f"EXIT: {process.returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}\n")
            log.flush()
            if process.returncode:
                try:
                    refusal = json.loads(stdout).get('stop_reason') == 'refusal'
                except (ValueError, AttributeError):
                    refusal = False
                return self.failed('model_refusal' if refusal else 'cli_exit', path)
            try:
                action = parse_result(stdout, self.model)
            except (ValueError, TypeError, KeyError) as error:
                return self.failed('invalid_decision', path)
            self.health = {'state': 'ok', 'failures': 0, 'reason': None, 'retry_after': 0}
            self.feedback = None
            return action

    def backoff_action(self):
        seconds = max(30, min(300, int(self.health['retry_after'] - time.time()) + 1))
        return json.dumps({'thought': '[harness] model failure cooldown; no model decision or market action',
                           'action': 'sleep', 'args': {'seconds': seconds, 'why': self.health['reason']}})

    def failed(self, reason, path):
        count = self.health['failures'] + 1
        cooldown = reason == 'model_refusal' or count >= 3
        self.health = {'state': 'backoff' if cooldown else 'error', 'failures': count,
                       'reason': reason, 'retry_after': time.time() + 300 if cooldown else 0}
        self.feedback = ('The previous model response was refused. No action executed. Do not bypass the refusal; '
                         'explain the limitation with write_note or sleep.' if reason == 'model_refusal' else
                         'Adapter feedback: the previous CLI reply could not be accepted; NO action executed. '
                         'Return exactly ONE JSON object with thought, action and args, without commentary. '
                         'Do not emit multiple actions or use CLI tools. Read the latest tool/evidence error before retrying.')
        evidence = self.root / 'logs/model-health.jsonl'
        with evidence.open('a') as stream:
            stream.write(json.dumps({'at': time.time(), 'model': self.model, **self.health,
                                     'log': str(path.relative_to(self.root))}) + '\n')
        if cooldown:
            return self.backoff_action()
        raise ValueError(f'Claude adapter {reason}; see {path.relative_to(self.root)}')
