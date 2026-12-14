# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Server-owned checkout context for an isolated runtime/forge hand-off."""

from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
import re
from time import time

from adapter_checkout import CheckoutTurn

TRUSTED_TOOLS = frozenset({"shop_handler", "shop_stock_delivery", "shop_checkout_guard", "shop_reply_recovery"})
PROOF_FIELD = "server_checkout_turn"
TURN = re.compile(r"[a-f0-9]{32}\Z")
_CURRENT = ContextVar("r4_current_checkout_turn", default=None)
_BINDING = ContextVar("r4_current_checkout_binding", default=None)
_INGRESS = ContextVar("r4_server_a2a_ingress", default=None)


@contextmanager
def checkout_transport(turn, binding=None):
    """The caller resolves the current request before invoking any tools."""
    token = _CURRENT.set(turn)
    bound = _BINDING.set(binding)
    try:
        yield
    finally:
        _CURRENT.reset(token)
        _BINDING.reset(bound)


def tool_envelope(tool, mode):
    turn = _CURRENT.get()
    if mode != "call" or tool not in TRUSTED_TOOLS or turn is None:
        return {}
    return {PROOF_FIELD: {"task": turn.task, "turn": turn.turn, "now": turn.now,
                          "lines": turn.lines}}


def current_server_turn():
    return _CURRENT.get()


def read_tool_envelope(request, tool, mode, *, clock=time):
    """Read the runner's top-level envelope, never user-supplied tool args."""
    if tool not in TRUSTED_TOOLS or mode != "call":
        return None
    value = request.get(PROOF_FIELD)
    if not isinstance(value, Mapping):
        return None
    arguments = request.get("args") or {}
    if not isinstance(arguments, Mapping):
        return None
    task = arguments.get("task_id") or arguments.get("task")
    lines = value.get("lines")
    issued_at = value.get("now")
    reference = value.get("turn")
    if (not isinstance(task, str) or not task or value.get("task") != task
            or not isinstance(reference, str) or not TURN.fullmatch(reference)
            or type(issued_at) is not int or not 0 <= int(clock()) - issued_at < 600
            or not isinstance(lines, (tuple, list)) or not lines
            or not all(isinstance(line, dict) for line in lines)):
        return None
    return CheckoutTurn(task, reference, issued_at, tuple(lines), {})


def stage_toolbox(source):
    anchor = '        env = {k: os.environ[k]'
    capture = '            printed = p.stdout.split(MARK)[0].strip()\n'
    if any(source.count(part) != 1 for part in (anchor, capture)):
        raise ValueError("the pinned toolbox subprocess envelope was not found")
    return (source.replace(anchor, '        from checkout_turn_transport import tool_envelope, receive_native_facts\n'
                          '        req.update(tool_envelope(name, mode))\n' + anchor, 1)
            .replace(capture, '            receive_native_facts(name, out)\n'+capture, 1))


def receive_native_facts(tool, result):
    facts = result.pop("server_checkout_facts", None)
    binding = _BINDING.get()
    if binding is not None and tool in TRUSTED_TOOLS and isinstance(facts, list):
        binding.ingest(tool, facts)


@contextmanager
def server_ingress(slot):
    reference = _INGRESS.set(slot)
    try:
        yield
    finally:
        _INGRESS.reset(reference)


def remember_ingress_binding(binding):
    if (slot := _INGRESS.get()) is not None:
        slot["binding"] = binding


def stage_forge_runner(source):
    anchor = '    kit = Kit(req, p, mode == "test")\n'
    return_slot = '            out = {"ok": True, "result": ns["run"](req.get("args") or {}, kit)}\n'
    if any(source.count(part) != 1 for part in (anchor, return_slot)):
        raise ValueError("the pinned forge request entry was not found")
    return (source.replace(anchor, anchor +
        '    if "server_checkout_turn" in req:\n'
        '        sys.path.insert(0, str(Path(__file__).resolve().parent))\n'
        '        from checkout_turn_transport import read_tool_envelope\n'
        '        kit.checkout_turn = read_tool_envelope(req, tool.name, mode)\n', 1)
        .replace(return_slot, '''            if getattr(kit,"checkout_turn",None):
                from checkout_turn_transport import checkout_transport
                with checkout_transport(kit.checkout_turn):
                    out = {"ok": True, "result": ns["run"](req.get("args") or {}, kit)}
            else:
    '''+return_slot +
                 '            if getattr(kit,"checkout_turn",None) and getattr(kit,"checkout_provider_facts",None):\n'
                 '                out["server_checkout_facts"] = kit.checkout_provider_facts\n', 1))


def stage_a2a_fallback(source):
    direct = '''            if h:
                out = await asyncio.to_thread(toolbox.call, h, {"text": text, "data": data, "claimed_from": claim,
                                                                "task_id": task.id,
                                                                "context_id": task.context_id, "history": hist[-20:]})'''
    relay = '''                ev = mind.deliver(Event("a2a", frm, text, data, task.id, hist))'''
    if any(source.count(part) != 1 for part in (direct, relay)):
        raise ValueError("the native A2A fallback event was not found")
    return (source.replace(direct, '''            from checkout_turn_transport import server_ingress
            checkout_slot = {}
            if h:
                with server_ingress(checkout_slot):
                    out = await asyncio.to_thread(toolbox.call, h, {"text": text, "data": data, "claimed_from": claim,
                                                                    "task_id": task.id,
                                                                    "context_id": task.context_id, "history": hist[-20:]})''', 1)
            .replace(relay, '''                pending = Event("a2a", frm, text, data, task.id, hist)
                pending.checkout_binding = checkout_slot.get("binding")
                ev = mind.deliver(pending)''', 1))


def stage_checkout_ingress(source):
    """Bind only a server-resolved turn; no value is read from customer args."""
    direct = "def checkout_tool_call(toolbox, name, args, call, stamp):\n"
    relay = "def guarded_reply(mind, args, call, stamp, guard_call=None):\n"
    if any(source.count(anchor) != 1 for anchor in (direct, relay)):
        raise ValueError("the pinned A2A ingress and relay were not found")
    source = source.replace(direct, '''def checkout_tool_call(toolbox, name, args, call, stamp, *, binding=None, current_turn=None):
    from checkout_turn_transport import checkout_transport
    with checkout_transport(binding.current if binding else current_turn, binding):
        return _checkout_tool_call(toolbox, name, args, call, stamp, binding)


def _checkout_tool_call(toolbox, name, args, call, stamp, binding):
''', 1).replace(relay, '''def guarded_reply(mind, args, call, stamp, guard_call=None, *, binding=None, current_turn=None):
    from checkout_turn_transport import checkout_transport
    with checkout_transport(binding.current if binding else current_turn, binding):
        return _guarded_reply(mind, args, call, stamp, guard_call, binding)


def _guarded_reply(mind, args, call, stamp, guard_call, binding):
''', 1)
    anchor = "        if len(named)==1 and set(named)==set(scope.get(\"scope_skus\") or []):"
    direct_recover = "    answer=recover_shop_reply(toolbox,call,inquiry,scope,out.get(\"result\"),stamp)"
    relay_recover = "        record=recover_shop_reply(mind.toolbox,guard_call,row_args,checked,record,stamp)"
    direct_result = '''    result=checkout_response(answer,address,args["task_id"],toolbox.root,"a2a_handler",
                             recovered,stamp,gate,text if presentation else None)'''
    relay_result = '''    updated=checkout_response(record,mind.toolbox.ctx.get("addresses",{}).get("shop"),
                              ev.task,mind.root,"model_reply",signature_issue(raw),stamp,gate,
                              raw if presentation else None)'''
    if any(source.count(part) != 1 for part in (anchor, direct_recover, relay_recover, direct_result, relay_result)):
        raise ValueError("the pinned A2A rendering and recovery stages were not found")
    return (source.replace(anchor, anchor.replace("if len", "if binding is None and len"), 1)
            .replace(direct_recover, '    answer=out.get("result") if binding else recover_shop_reply(toolbox,call,inquiry,scope,out.get("result"),stamp)', 1)
            .replace(relay_recover, '        if binding is None:\n    '+relay_recover, 1)
            .replace(direct_result, '''    if binding:
        result=binding.publish(checkout_response, answer, address, toolbox.root, "a2a_handler", stamp, text, recovered, gate)
    else:
    '''+direct_result, 1)
            .replace(relay_result, '''    if binding:
        updated=binding.publish(checkout_response, record, mind.toolbox.ctx.get("addresses",{}).get("shop"),
                                mind.root, "model_reply", stamp, raw, signature_issue(raw), gate)
    else:
    '''+relay_result, 1))
