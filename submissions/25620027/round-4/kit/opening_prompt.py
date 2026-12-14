# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Supply a focused brief inside the kit's official ReAct loop on owner request."""

import ast
from contextvars import ContextVar
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


MARKER = re.compile(r"^\[\[r4-open:([0-9a-z_]{3,72})\]\](?:\s|$)")
CURRENT = ContextVar("r4_opening_brief", default=None)


def function_contract(logic):
    try:
        functions = ast.parse(logic).body
    except SyntaxError:
        # The official read tool limits a file to 12,000 characters.
        return [{"signature": line} for line in logic.splitlines()
                if line.startswith("def ") and len(line) <= 240]
    lines = logic.splitlines()
    contract = []
    for fn in functions:
        if not isinstance(fn, ast.FunctionDef) or fn.name.startswith("__"):
            continue
        returns = [ast.get_source_segment(logic, node) for node in ast.walk(fn)
                   if isinstance(node, ast.Return) and node.value is not None]
        public = [source for source in returns if source and len(source) <= 240]
        contract.append({"signature": lines[fn.lineno-1], "returns": public[:3]})
    return contract


def read_contract(toolbox, name):
    read = toolbox.read(name)
    return function_contract(read["logic.py"]) if isinstance(read, dict) else None


def opening_brief(mind, events, specs, plan):
    if len(events) != 1 or events[0].kind != "human":
        return None
    event = events[0]
    match = MARKER.match(event.text)
    if not match or match[1] not in plan:
        return None
    step = plan[match[1]]
    tool = step["tool"]
    current = mind.toolbox.tools.get(tool)
    file = specs / (match[1] + ".md")
    if not file.is_file():
        return None
    doc = file.read_text(encoding="utf-8")
    permission = step.get("permission")
    if current:
        data = (current["dir"] / "logic.py").read_bytes()
        doc = doc.replace("__VERSION__", str(current["version"]))
        doc = doc.replace("__DIGEST__", hashlib.sha256(data).hexdigest())
        if step.get("preserve_permission", True):
            permission = current["perm"]
    host = urlsplit(mind.ctx["market"]).hostname
    doc = doc.replace("MARKET_HOST", host)
    if permission:
        permission = {**permission, "network": [host if x == "MARKET_HOST" else x for x in permission.get("network", [])]}
    required = [tool, *step.get("depends", [])]
    contracts = {name: read_contract(mind.toolbox, name) for name in dict.fromkeys(required)}
    return (mind, event, step, doc, permission, contracts, host, current and current["version"])


def install(kit, specs, plan):
    run_once = kit.Mind.run_once
    complete = kit.Model.complete

    def run(mind, events):
        brief = opening_brief(mind, events, specs, plan)
        token = CURRENT.set(brief)
        try:
            return run_once(mind, events)
        finally:
            CURRENT.reset(token)

    def focused(model, messages, *args, **kwargs):
        brief = CURRENT.get()
        if brief is None:
            return complete(model, messages, *args, **kwargs)
        mind, event, step, doc, permission, contracts, host, old_version = brief
        actions = [m["content"] for m in messages if m["role"] == "assistant"]
        last = kit.parse(actions[-1]) if actions else None
        action = last.get("action") if last else None
        active = mind.toolbox.tools.get(step["tool"], {})
        new_approval = active.get("version", 0) > (old_version or 0)
        if action == "reply" or event.done.is_set():
            instruction = "Call sleep for 900 seconds now. No further action."
        elif action == "forge_tool" or action == "read_tool":
            observation = next((m["content"] for m in reversed(messages) if m["role"] == "user"
                                and m["content"].startswith("Observation:")), "")
            if step.get("after") and new_approval:
                call = {"thought": "Run the approved tool once", "action": step["tool"], "args": step["after"]}
                instruction = (f"Your installed tools now include {step['tool']} v{active['version']}. "
                               "Its official test passed. Execute it directly now.\n"
                               + json.dumps(call) + "\nThis is the requested tool action for this step.")
            elif action == "forge_tool":
                instruction = f"Call reply to {event.id} with a short truthful result from this observation. " + observation[:500]
            else:
                instruction = ""
        elif action == step["tool"] and step.get("after"):
            instruction = f"Call reply to {event.id} with a short summary of the last tool observation.\n" + messages[-1]["content"][:500]
        else:
            instruction = ""
        if not instruction:
            read_followup = ("The official read_tool turn has already run. Submit forge_tool now, exactly once. "
                             "The required approved signatures and returns are below. Do not read again. "
                             if action == "read_tool" else "")
            instruction = (
                f"Owner request {event.id}. Submit one official forge_tool action for {step['tool']}. "
                + read_followup
                + "Use exact function contracts, write logic.py and a runnable def test(run, kit) in one JSON response. "
                "Use mocked HTTP and the card contract. Tests must make no writes unless allowed; "
                "use a unique relative directory below state/_test for any authorized test write, and clean it. "
                "Do not use an external temporary directory. Output at most 4,000 tokens. "
                "Read the active host, fees, and supply schedule when the tool runs, from the kit market URL, verified state, "
                "or official card responses. The forge test uses offline fixture values only. Do not wait for live data. "
                "Perform this one forge and report the result. The surrounding kit still applies its normal permission and test checks.\n"
                f"Market host: {host}. Permission for this stage: {json.dumps(permission, ensure_ascii=False)}\n"
                f"Read-only active tool contracts: {json.dumps(contracts, ensure_ascii=False)}\n"
                f"Approved rehearsal signatures and returns: {json.dumps(step.get('approved_contract'), ensure_ascii=False)}\n"
                f"Owner's message: {event.text[:1500]}\n\n{doc}"
            )
        return complete(model, [messages[0], {"role": "user", "content": instruction}], *args, **kwargs)

    kit.Mind.run_once = run
    kit.Model.complete = focused


def attach(kit, image=Path("/opt/r4")):
    plan = json.loads((image / "opening-order.json").read_bytes())
    install(kit, image / "forge_specs", plan)
