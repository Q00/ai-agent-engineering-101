"""Apply after the December 13 Shop deployment. Existing protected tools are unchanged."""
from release import K, R, source, change, install, digest

PIN = "602ed90869ed8e86d90dadde1b79cd62adf3e3b715abef2c53569eacc63b6a26"


def candidate():
    text = source(K/"agent_kit.py",PIN)
    text = change(text, "import onj_stock, onj_turn", "import onj_stock, onj_turn, onj_service")
    text = change(text, '                         "견적 문의나 미발급 답변에는 발급을 약속하지 마세요.")',
                  '''                         "일반 응대에는 결제서·발급·첨부·전송 문구를 쓰지 말고 품명, 가격, 조건만 답하세요. "
                         "마지막 질문이 필요하면 '이 조건으로 구매하시겠어요?'라고만 하세요.")
            sheet = onj_service.price_sheet(self.root, customers[0].claim)
            if sheet:
                parts.append(sheet)''')
    text = change(text, "                args = onj_turn.supply_limits(args, time.time())",
                  """                args = onj_turn.supply_limits(args, time.time())
                return _model_safe(onj_service.serve_during_supply(self, args))""")
    text = change(text, "    def run_once(self, events):",
                  "    def run_once(self, events, *, customer_only=False):")
    text = change(text, '        messages = [{"role": "system", "content": system}, {"role": "user", "content": self.context(events)}]',
                  '''        # Never resume a completed customer request as an ordinary work item.
        ordinary = [ev for ev in events if ev.kind != "a2a" or "shop" not in self.roles]
        messages = [{"role":"system","content":system}]
        if not customer_only:
            messages.append({"role":"user","content":self.context(ordinary)})''')
    text = change(text, "            active_ids = tuple(ev.id for ev in waiting)",
                  """            if customer_only and not waiting:
                return
            active_ids = tuple(ev.id for ev in waiting)""")
    text = change(text, '            new = [ev for ev in self.fresh()',
                  '            new = [] if customer_only else [ev for ev in self.fresh()')
    if text.count("if customer_ids and (name not in A2A_ACTIONS")!=1:
        raise ValueError("customer-only tool guard required")
    return text


def plan():
    return [(K/"onj_service.py",(R/"onj_service.py").read_bytes(),None),
            (K/"agent_kit.py",candidate(),PIN)]


def deploy(apply=False):
    files = plan()
    for path, raw, pin in files:
        install(path,raw,pin)
    if apply:
        for path, raw, pin in files:
            install(path,raw,pin,apply=True)
