"""Hook validated economic ceilings and a read-only stock prefetch into Shop."""
from pathlib import Path
from release import K,source,change,install

V=Path(__file__).resolve().parent
PIN="d83d55ab044915a428b798ab75dede1c345dc354c1507fd39e6de5d83af2b98f"


def candidate():
    text=source(K/"agent_kit.py",PIN)
    text=change(text,"import onj_stock, onj_turn, onj_service","import onj_stock, onj_turn, onj_service, onj_advice")
    text=change(text,"            sheet = onj_service.price_sheet(self.root, customers[0].claim)",
        """            parts.append(onj_advice.customer_guidance())
            sheet = onj_advice.customer_context(self, customers[0])""")
    text=change(text,"                parts.append(sheet)",'''                parts.append(sheet)
            else:
                parts.append("실시간 재고 대조가 필요합니다. shop_inventory 결과를 확인한 뒤 안내하세요.")
        elif "shop" in self.roles:
            parts.append(onj_advice.decision_context(self.root))''')
    text=change(text,"                return _model_safe(onj_service.serve_during_supply(self, args))",
        '''                try:
                    args = onj_advice.cap_args(self.root, args, time.time())
                except (OSError,ValueError,TypeError,KeyError,AttributeError):
                    return {"ok":True,"result":{"ok":False,"blocked":"await_fresh_evidence",
                            "message":"수요·정산·재고 대조 중입니다. 이번 사입을 보류하고 다음 갱신을 기다리세요."}}
                result = _model_safe(onj_service.serve_during_supply(self, args))
                if isinstance(result,dict):
                    result["plan_counts"] = [len(args["exclude_skus"]),len(args["qty_override"])]
                return result''')
    # During initial join the shop can already receive A2A requests. Start Mind
    # before waiting on the independent owner tunnel, without changing its gate.
    text=change(text,'''            if a.app_tunnel:
                # Keep a joined shop while the separately gated app waits for its URL.
                app_tunnel = recover_miniapp_tunnel(None, a.app, ctx)
''',"")
    text=change(text,'''            log("[app] waiting up to 20 s for the page to offer its tools")
            web.state.page_seen.wait(20)''','''            # Browser tools are registered when a page connects.
            if "shop" not in roles:
                web.state.page_seen.wait(20)''')
    text=change(text,"        misses, n = 0, 0",'''        if a.app and a.app_tunnel:
            app_tunnel = recover_miniapp_tunnel(None, a.app, ctx)
        misses, n = 0, 0''')
    if not (text.index('name="shop-mind"')<text.index("app_tunnel = recover_miniapp_tunnel(None")):
        raise ValueError("check Shop startup order")
    return text


def plan():
    return [(K/"onj_advice.py",(V/"onj_advice.py").read_bytes(),None),
            (K/"onj_service.py",(V/"onj_service.py").read_bytes(),"f72f335121384e88"),
            (K/"agent_kit.py",candidate(),PIN)]


def deploy(apply=False):
    files=plan()
    for file,raw,pin in files:
        install(file,raw,pin)
    if apply:
        for file,raw,pin in files:
            install(file,raw,pin,apply=True)
