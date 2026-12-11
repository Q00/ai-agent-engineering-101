"""One-case model egress policy and bounded, private JSON-line IPC."""

import json
import queue
import re
import threading
import unicodedata

MAX_FRAME = 8 * 1024 * 1024
MAX_PROMPT = 36_000
MODEL = "gpt-5.6-terra"
SKU = re.compile(r"G[0-9a-f]{8}", re.I)
ADDRESS = re.compile(r"(?<![\w])0x[0-9a-f]{40}(?![0-9a-f])", re.I)
SENSITIVE = re.compile(
    r"otp|password|passwd|secret|jwt|bearer|private.?key|api.?key|authorization|"
    r"ssh|pem|token|https?://|www\.|@|access.?code|verification.?code|"
    r"비밀|인증\s*(?:번호|코드|키)|접근|출입|공동현관|현관|비밀번호|암호|"
    r"토큰|시크릿|개인키|주소|우편번호|전화번호|연락처|"
    r"(?:동|로|길|읍|면|리)\s*\d+(?:-\d+)?\s*(?:번지|동|호|\b)|"
    r"\b[\w-]{6,}\.[\w-]{6,}\.[\w-]{6,}\b|\d{2,4}[- ]\d{3,4}[- ]\d{4}|"
    r"(?:checkout|구매\s*확정)\s*[:=]?\s*[a-f0-9]{8,}|"
    r"\b(?:[a-z]+[0-9]|[0-9]+[a-z])[a-z0-9_-]{15,}\b",
    re.I,
)
PLAIN = re.compile(r"""[가-힣ㄱ-ㅎㅏ-ㅣa-zA-Z0-9 \t\n.,!?~%+×/()"'“”‘’·:;–—₩㎏㎖\[\]-]+""")
LONG_NUM = re.compile(r"(?<![\w,])(?:\d{4,}|\d{1,3}(?:,\d{3})+)(?![\d,])")


class BoundaryError(Exception):
    """Never include rejected values in diagnostic text."""


def require(condition, code):
    if not condition:
        raise BoundaryError(code)


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def decode(raw):
    def pairs(items):
        d = dict(items)
        require(len(d) == len(items), "duplicate_field")
        return d

    def constant(_):
        raise BoundaryError("nonfinite")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)


class Wire:
    """Non-terminal pipe. No tracing, file spool, or error payloads."""

    def __init__(self, reader, writer):
        self.writer = writer
        self.incoming = queue.Queue(maxsize=1)

        def collect():
            try:
                while line := reader.readline(MAX_FRAME + 2):
                    if len(line) > MAX_FRAME or not line.endswith(b"\n"):
                        break
                    self.incoming.put(line)
            except (OSError, ValueError):
                pass
            self.incoming.put(None)

        threading.Thread(target=collect, daemon=True).start()

    def send(self, obj):
        data = encode(obj)
        require(len(data) < MAX_FRAME, "frame_size")
        self.writer.write(data + b"\n")
        self.writer.flush()

    def receive(self, timeout):
        try:
            data = self.incoming.get(timeout=max(0, timeout))
        except queue.Empty:
            # A timed-out pipe must not be reused: a late model result could
            # otherwise become the next case's first decision.
            raise BoundaryError("pipe_timeout") from None
        require(data is not None, "pipe_closed")
        return decode(data)


def free_text(raw, aliases=(), *, limit=1500):
    require(type(raw) is str and 0 < len(raw) <= limit and bool(raw.strip()), "text_shape")
    text = unicodedata.normalize("NFKC", raw)
    # Match embedded forms conservatively. Short all-letter IDs are not replaced
    # inside words; a labeled/ambiguous identifier then trips the text guard.
    for key, label in sorted(aliases, key=lambda kv: -len(kv[0])):
        text = re.sub(r"(?<![a-zA-Z0-9_])" + re.escape(unicodedata.normalize("NFKC", key))
                      + r"(?![a-zA-Z0-9_])", label, text, flags=re.I)
    text = ADDRESS.sub("[배송지가명]", text)
    require(bool(PLAIN.fullmatch(text)) and not SENSITIVE.search(text), "unreviewable_text")
    # Bare long numbers could be access codes. Allow explicitly qualified
    # purchase amounts, weights and sizes, not just any sequence of digits.
    for match in LONG_NUM.finditer(text):
        require(bool(re.match(r"\s*(?:원|크레딧|g\b|kg\b|ml\b|mL\b|원대)", text[match.end():], re.I)),
                "ambiguous_number")
    # Reject opaque encodings and unknown long machine identifiers. SKUs are
    # allowed separately, not by this arbitrary-identifier rule.
    require(not re.search(r"[A-Za-z0-9_+/=-]{24,}", text), "opaque_text")
    return text


def case_projection(args):
    allowed = {"text", "claimed_from", "task_id", "context_id", "data", "history"}
    require(type(args) is dict and not (args.keys() - allowed) and args.get("data") is None, "a2a_input")
    buyer, task, ctx = (args.get(k) for k in ("claimed_from", "task_id", "context_id"))
    require(type(task) is str and bool(task), "a2a_input")
    require(all(x is None or (type(x) is str and 0 < len(x) <= 256) for x in (buyer, task, ctx)), "a2a_input")
    aliases = tuple((x, label) for x, label in ((buyer, "buyer-qa"), (task, "task-qa"),
                                               (ctx, "context-qa")) if x)
    history = args.get("history", [])
    require(type(history) is list and len(history) <= 8, "history_shape")
    earlier = []
    for i, row in enumerate(history):
        key = "them" if i % 2 == 0 else "you"
        require(type(row) is dict and set(row) == {key} and type(row[key]) is str, "history_shape")
        # A previous customer message belongs to this fixture's task. Previous
        # seller responses are not retransmitted, nor restored as kit offers.
        if key == "them":
            earlier.append(free_text(row[key], aliases))
    return {"text": free_text(args.get("text"), aliases), "earlier_customer_inquiries": earlier,
            "buyer": "buyer-qa" if buyer is not None else None, "task_id": "task-qa"}, aliases


def inventory_rows(stock, holds, now, aliases):
    require(type(stock) is list and len(stock) <= 4000 and type(holds) is dict, "inventory_shape")
    groups = {}
    for u in stock:
        require(type(u) is dict, "inventory_shape")
        sku, grade, unit = u.get("sku"), u.get("grade"), u.get("unit")
        require(type(sku) is str and SKU.fullmatch(sku) and grade in ("A", "B", "C")
                and type(unit) is str, "inventory_shape")
        hold = holds.get(unit, {})
        require(type(hold) is dict and type(hold.get("until", 0)) in (int, float), "fixture_hold")
        hours = u.get("hours_left")
        if type(hours) not in (int, float):
            exp = u.get("expires_at")
            hours = (exp - now) / 3600 if type(exp) in (int, float) and exp > 0 else None
        if (hold.get("until", 0) > now or u.get("cert") is None or
                u.get("expired") or u.get("is_expired") or
                (str(u.get("kind") or "").lower() == "food" and (hours is None or hours < 1))):
            continue
        name = free_text(u.get("name") or sku, aliases, limit=160)
        groups[sku, grade, name] = groups.get((sku, grade, name), 0) + 1
    return [dict(sku=sku, grade=grade, name=name, count=count)
            for (sku, grade, name), count in sorted(groups.items())]


def move_for_model(raw, event_id):
    """Validate before dispatch; only a structured, narrow echo is model-visible."""
    require(type(raw) is str and len(raw) <= 6000, "bad_model_move")
    move = decode(raw.encode("utf-8"))
    require(type(move) is dict and not (move.keys() - {"thought", "action", "args"}), "bad_model_move")
    action, args = move.get("action"), move.get("args")
    require(type(action) is str and type(args) is dict, "bad_model_move")
    if action == "reply":
        require(not (args.keys() - {"to", "text", "state"}) and args.get("to") == event_id
                and args.get("state", "input_required") in ("input_required", "completed", "rejected")
                and type(args.get("text")) is str and 0 < len(args["text"]) <= 4000, "bad_model_move")
        # The delivered reply is judged locally. It is never echoed to the model.
        echo = None
    elif action == "sales_handler":
        require(not (args.keys() - {"mode", "sku", "grade", "quantity", "task_id", "to"})
                and args.get("mode") == "quote" and type(args.get("sku")) is str and SKU.fullmatch(args["sku"])
                and args.get("grade") in ("A", "B", "C")
                and type(args.get("quantity")) is int and args["quantity"] == 1
                and args.get("task_id") == "task-qa" and args.get("to", event_id) == event_id, "bad_model_move")
        echo = dict(action=action, args=args)
    elif action == "shop_inventory":
        require(not (args.keys() - {"query", "sku", "grade"}), "bad_model_move")
        for key, value in args.items():
            require(type(value) is str and len(value) <= 160, "bad_model_move")
            if key == "sku":
                require(bool(SKU.fullmatch(value)), "bad_model_move")
            if key == "grade":
                require(value in ("A", "B", "C"), "bad_model_move")
        # Query is used locally but not reflected into the next request.
        echo = dict(action=action, args={k: v for k, v in args.items() if k != "query"})
    else:
        raise BoundaryError("bad_model_move")
    return encode(dict(action=action, args=args)).decode("utf-8"), echo
