"""Reading the kit's messages: which executor moves next, and what the run has seen. Pure functions, no model."""
import json

WAITING = ("Messages waiting for you", "New messages waiting for you")
FIXED = ("forge_tool", "read_tool", "reply", "write_note", "sleep")
BUY_WORDS = ("buy", "order", "pay", "purchase", "restock", "stock", "wholesale", "procure", "supply", "mandate", "settle")
SELL_WORDS = ("sell", "price", "quote", "checkout", "card", "handler", "customer", "reply", "forum", "post", "listing")


def parse_move(text):
    """The first JSON object in the text that names an action (as the kit parses it), or None."""
    dec, i = json.JSONDecoder(), (text or "").find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict) and isinstance(obj.get("action"), str):
            return obj
        i = text.find("{", i + 1)
    return None


def parse_object(text, key):
    """The first JSON object in the text that has `key`, or None."""
    dec, i = json.JSONDecoder(), (text or "").find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict) and key in obj:
            return obj
        i = text.find("{", i + 1)
    return None


def waiting(messages):
    """True when the newest message the kit sent lists messages waiting for an answer."""
    last = next((m for m in reversed(messages) if m.get("role") == "user"), None)
    return bool(last) and any(w in str(last.get("content")) for w in WAITING)


def is_run_start(messages):
    return len([m for m in messages if m.get("role") == "assistant"]) == 0


def last_action(messages):
    for m in reversed(messages):
        if m.get("role") == "assistant":
            mv = parse_move(str(m.get("content")))
            return (mv or {}).get("action", ""), (mv or {}).get("args") or {}
    return "", {}


def words_in(text, words):
    t = text.lower()
    return any(w in t for w in words)


def pick_executor(messages, brief):
    """seller when someone waits for an answer; otherwise whoever owns the last move's work; otherwise the brief's
    focus."""
    if waiting(messages):
        return "seller"
    action, args = last_action(messages)
    hint = action if action not in ("forge_tool", "read_tool") else f"{action} {args.get('name', '')}"
    if action and action != "sleep":
        if words_in(hint, BUY_WORDS):
            return "buyer"
        if words_in(hint, SELL_WORDS):
            return "seller"
    focus = (brief or {}).get("focus")
    return focus if focus in ("seller", "buyer") else "seller"


def render(messages, limit=80_000):
    """The kit's conversation after its system prompt, as one prompt for a CLI call. The oldest steps go first when
    it is too long (the kit already trims at 90,000 characters)."""
    body = [m for m in messages if m.get("role") != "system"]
    if not body:
        return ""
    head = "=== The situation (from the kit) ===\n" + str(body[0].get("content"))
    steps, n = [], 0
    for m in body[1:]:
        if m.get("role") == "assistant":
            n += 1
            steps.append(f"[move {n}]\n{m.get('content')}")
        else:
            steps.append(f"[kit]\n{m.get('content')}")
    while steps and len(head) + sum(len(s) for s in steps) > limit:
        steps.pop(0)
    out = head
    if steps:
        out += "\n\n=== This run so far ===\n" + "\n\n".join(steps)
    return out


def new_observation(messages):
    """The newest (move, observation) pair, when the move was a market tool and not a fixed move: what the analyst
    reads later."""
    if len(messages) < 2 or messages[-1].get("role") != "user" or messages[-2].get("role") != "assistant":
        return None
    mv = parse_move(str(messages[-2].get("content")))
    if not mv or mv.get("action") in ("read_tool", "write_note", "sleep", "consult"):
        return None
    obs = str(messages[-1].get("content"))
    if obs.startswith("Observation: "):
        obs = obs[len("Observation: "):]
    obs = obs.split("\n\nNew messages")[0].split("\n\nYour tools now:")[0][:3000]
    args = mv.get("args") or {}
    if mv["action"] == "forge_tool":                 # what was built and whether its test passed, not the code
        args = {"name": args.get("name"), "description": str(args.get("description", ""))[:200]}
    elif mv["action"] == "reply":                    # a conversation with a customer or an agent
        args = {"to": args.get("to"), "text": str(args.get("text", ""))[:300], "state": args.get("state")}
    return {"tool": mv["action"], "args": args, "observation": obs}


def render_delta(messages, start):
    """The kit's messages from index `start` on, for a session that has seen everything before it: observations, and
    moves a teammate made in the meantime."""
    out = []
    for m in messages[start:]:
        if m.get("role") == "assistant":
            out.append(f"[move by a teammate]\n{m.get('content')}")
        elif m.get("role") == "user":
            out.append(f"[kit]\n{m.get('content')}")
    return "\n\n".join(out)
