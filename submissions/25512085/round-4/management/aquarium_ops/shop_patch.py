"""Compose the verified transport baseline with bounded read and reply changes."""
from release import change, R, K, P, source, install
import pricing_source

PIN = "035c5cf7e4b66f0e34c4ff1cf7d0b4b77ca42c2afe0ccc63065b6e8a2f98da56"
BDI = "aaf28037946f1e3357f2ec7ce71c4fdf49782a14a2254b6d4668ff113f86d3f3"
LINT = "7a586d164db6bc4aea260bf6481666c094ba5b7ac6e015ff4682e7d67be4c8d9"


def candidate(text):
    text = change(text, "import sealed_cycle\n", "import sealed_cycle\nimport onj_stock, onj_turn\n")
    text = change(text, '            from approved_forge_reservation_summary import loop as reservation_summary_loop',
                  '''            if market.base.rstrip("/") == onj_stock.MARKET:
                threading.Thread(target=onj_stock.loop, args=(d, ctx, toolbox.stop_rescan, log),
                                 daemon=True, name="inventory-projection").start()
            from approved_forge_reservation_summary import loop as reservation_summary_loop''')
    # Hold the oldest request stable when other customers arrive. Keep all
    # customer lock checks, the live queue, and operation preemption intact.
    start = text.index("        customer_ids = ()")
    end = text.index("    def loop(self):", start)
    run = text[start:end]
    if run.count("self.waiting_customers()") != 3:
        raise ValueError("unexpected waiting guards")
    run = run.replace("self.waiting_customers()", "self.waiting_customers()[:1]")
    text = text[:start]+run+text[end:]
    text = change(text, '        notes = self.notes()', '        notes = "" if restricted else self.notes()')
    text = change(text, '        parts.append(tools_block)', '''        if restricted:
            # Keep policy and tool metadata but omit unrelated market directory,
            # old notes, and other buyers' historical context.
            parts = parts[:4]
            parts.append("한 번의 shop_inventory로 여러 품목을 조회하고 결과가 충분하면 즉시 답하세요. "
                         "반환된 price는 고객별 최종가입니다. 추가 할인 금지. 구매가 확정된 경우에만 "
                         "sales_handler에 task_id, sku, grade, quantity=1, price(정수)를 지정하세요. "
                         "견적 문의나 미발급 답변에는 발급을 약속하지 마세요.")
        parts.append(tools_block)''')
    text = change(text, '            return _model_safe(self.toolbox.call(name,args))',
                  '''            if name == "supply_batch":
                args = onj_turn.supply_limits(args, time.time())
            response = _model_safe(self.toolbox.call(name,args))
            if name == "shop_inventory" and "shop" in self.roles:
                return onj_turn.menu(self.root, response, waiting[0].claim if len(waiting)==1 else None)
            return response''')
    text = change(text, '        call_args = strip_waiting_args(args)',
                  '''        try:
            call_args = onj_turn.checkout_args(strip_waiting_args(args))
        except ValueError:
            return {"ok":False, "error":"가격이 다르거나 모호합니다. 고객에게 다시 확인하세요."}''')
    text = change(text, '        out = self.toolbox.call(name, call_args, deadline=ev.reply_by, manager_waiting=bind_live_waiting)',
                  '''        if ev.checkout_offer is not None:
            return {"ok":False, "error":"Checkout already exists for this message. Never sign again."}
        if ev.reply_by is not None and ev.reply_by-time.monotonic()<4:
            return {"ok":False,"error":"Insufficient time to issue safely. Do not retry."}
        out = self.toolbox.call(name, call_args, deadline=ev.reply_by, manager_waiting=bind_live_waiting)''')
    text = change(text, '        public_result=dict(safe["result"])',
                  '''        delivered = onj_turn.finish_issued(self, ev, call_args, result, data, ref)
        if delivered == "sent":
            self.step_log({"thought":None,"action":"reply","args":{"to":ev.id,"attached":True},
                           "observation":"sent","via":"verified_issuer"})
            return {"ok":True,"attached":True,"instruction":"Done. No further action for this message."}
        if delivered is not None:
            return {"ok":False,"error":"Attachment not confirmed. Do not retry or claim delivery."}
        public_result=dict(safe["result"])''')
    text = change(text, '"observation": text[:2000]})',
                  '**onj_turn.outcome(name, out), "observation": text[:2000]})')
    return text


def components():
    return [(K/"onj_prices.py", pricing_source.build((P/"tools/sales_handler/logic.py").read_bytes()), None),
            (K/"onj_stock.py", (R/"onj_stock.py").read_bytes(), None),
            (K/"onj_turn.py", (R/"onj_turn.py").read_bytes(), None),
            (K/"harness_bdi.py", (R/"harness_bdi.py").read_bytes(), BDI),
            (K/"harness_tool_linter.py", (R/"harness_tool_linter.py").read_bytes(), LINT),
            (K/"harness_tool_router.py", (R/"harness_tool_router.py").read_bytes(), "18c83e5b22345704"),
            (K/"agent_kit.py", candidate(source(K/"agent_kit.py", PIN)), PIN)]


def deploy(apply=False):
    files = components()
    for path, text, pin in files:
        install(path, text, pin)
    if apply:
        for path, text, pin in files:
            install(path, text, pin, apply=True)
