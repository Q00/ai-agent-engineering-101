"""Desk speaks the official kit format: kit system text first, desk brief as the user turn (kept as evidence)."""
from pathlib import Path
R = Path(__file__).resolve().parents[2]
p = R / 'customer_desk.py'; s = p.read_text(encoding='utf-8')
edits = [
("출력은 JSON 객체 하나만: {\"action\":\"reply\",\"reply\":\"고객에게 보낼 말\",\"offer\":\"unit id 또는 null\",\"checkout\":\"unit id 또는 null\"}\"\"\"",
 "이번 턴은 이 고객 메시지에 대한 reply 한 번뿐이다. 다른 도구·forge·sleep은 쓰지 않는다.\n"
 "출력은 JSON 객체 하나만: {\"thought\":\"짧게\",\"action\":\"reply\",\"args\":{\"text\":\"고객에게 보낼 말\",\"offer\":\"unit id 또는 null\",\"checkout\":\"unit id 또는 null\"}}\"\"\""),
("""            if isinstance(obj, dict) and isinstance(obj.get('reply'), str):
                return obj
""", """            if isinstance(obj, dict) and isinstance(obj.get('reply'), str):
                return obj
            a = obj.get('args') if isinstance(obj, dict) and obj.get('action') == 'reply' else None
            if isinstance(a, dict) and isinstance(a.get('text'), str):
                return {'reply': a['text'], 'offer': a.get('offer'), 'checkout': a.get('checkout')}
"""),
("""    def __init__(self, model, facts, checkout, log=print, deadline=DEADLINE, clock=time.time):
        self.model, self.facts, self.checkout = model, facts, checkout
""", """    def __init__(self, model, facts, checkout, log=print, deadline=DEADLINE, clock=time.time, system=None):
        self.model, self.facts, self.checkout, self.system = model, facts, checkout, system
"""),
("""        return [{'role': 'system', 'content': PROMPT},
                {'role': 'user', 'content': json.dumps(user, ensure_ascii=False, default=str)}]
""", """        body = json.dumps(user, ensure_ascii=False, default=str)
        if self.system:     # the market model desk serves only calls that open with the kit's own system text
            return [{'role': 'system', 'content': self.system},
                    {'role': 'user', 'content': 'CUSTOMER DESK TURN\n' + PROMPT + '\n\n' + body}]
        return [{'role': 'system', 'content': PROMPT}, {'role': 'user', 'content': body}]
"""),
("def production_desk(toolbox, log):", "def production_desk(toolbox, log, system=None):"),
("        toolbox._desk = Desk(model, facts, checkout, log=log)", "        toolbox._desk = Desk(model, facts, checkout, log=log, system=system)"),
]
for a, b in edits:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
p.write_text(s, encoding='utf-8')
m = R / 'market_runtime.py'; t = m.read_text(encoding='utf-8')
a = "customer_desk.production_desk(self, kit.log).handle(args)"
assert t.count(a) == 1
m.write_text(t.replace(a, "customer_desk.production_desk(self, kit.log, kit.WORLD + '\n\n' + kit.FORMAT).handle(args)"), encoding='utf-8')
print('patched')
