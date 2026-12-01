#!/usr/bin/env python3
"""Local mini app preview: real SDK/server, no market, wallets, tunnel or forging.

Default fixture mode is deterministic. --model uses the chosen Claude CLI login
for chat and the page's shopping_brief tool only, never a market action.
"""
import argparse
import json
from pathlib import Path
import threading
import time
import uuid

from local_support import ROOT, load_kit, run_id


class PreviewDebugger:
    """Explicit UI fixture. No model, trading or private server data."""
    def __init__(self): self.jobs = {}; self.conversation='preview'

    def history(self): return [j for j in self.jobs.values() if j['conversation']==self.conversation]

    def view(self): return {'conversation':self.conversation,'jobs':self.history()}

    def reset_conversation(self,expected):
        if expected!=self.conversation: raise RuntimeError('대화가 변경됐습니다.')
        self.conversation=uuid.uuid4().hex
        return self.view()

    def submit(self, text, mode, request_id, conversation=None):
        if conversation!=self.conversation: raise RuntimeError('대화가 변경됐습니다.')
        if request_id not in self.jobs:
            self.jobs[request_id]={'id':request_id,'text':text,'mode':mode,'at':time.time(),
                'conversation':self.conversation,'status':'completed','steps':[],
                'reply':('[로컬 모의 보고] 예시 재고 2개와 예시 매입 계획을 확인했습니다.\n실제 서버 기록·모델·시장에 접속하지 않았습니다.'
                         if mode=='report' else '[로컬 모의 대화] 실제 기록 없이 화면만 확인하는 답변입니다.')}
            if mode=='repair':
                self.jobs[request_id].update(reply='[로컬 모의 수정] 관측 도구가 긴 원장에서 시간 초과로 실패하던 것을 이어 읽기로 고쳤습니다. 실제 도구는 바뀌지 않았습니다.',
                    changes=[{'tool':'shop_evidence','version':322,'test':'passed'}],
                    steps=[{'at':time.time(),'action':'read_logs','summary':'최근 forge 기록 확인'},{'at':time.time(),'action':'read_tool','summary':'shop_evidence 읽기'},
                           {'at':time.time(),'action':'forge_tool','summary':'수정안 시험 후 교체'},{'at':time.time(),'action':'reply','summary':'결과 보고'}])
        return self.jobs[request_id]


def unit(n, sku, name, grade, cost, price, kind, supplied, expires, available=True):
    return {'id':f'fixture-unit-{n}','sku':'fixture-'+sku,'name':name,'grade':grade,'cost':cost,'available':available,'kind':kind,
            'supplied_at':supplied-742,'expires_at':None if expires is None else expires-742,
            'pricing':dict({'opening_price':price,'price_floor':price},**({'market_price':{'ordinary_price':price}} if n==1 else {}))}


def fixture_journal(now):
    """Invented wallet path for the screen preview only."""
    steps = [(-150000,'buy','쌀 2kg',-5882),(-140000,'buy','크리넥스 24롤',-12728),(-120000,'sell','크리넥스 24롤',18367),
             (-90000,'buy','고구마스틱',-2138),(-60000,'sell','쌀 2kg',6088),(-30000,'buy','고구마스틱',-2138),
             (-21000,'buy','세탁세제 3L',-7100),(-9000,'buy','우유 900ml',-1900),(-7000,'buy','크리넥스 24롤',-12728),
             (-4000,'sell','크리넥스 24롤',18367),(-2500,'buy','쌀 2kg',-5882)]
    balance, events = 5000000, []
    for offset, kind, name, amount in steps:
        fees = 247 if kind == 'buy' else 0
        balance += amount-fees
        events.append({'at':now+offset,'kind':kind,'name':name+' · 화면 예시','units':1,'amount':amount,'fees':fees,'balance':balance})
    return {'capital':5000000,'balance':balance,'other_credits':247*8,'events':events}


def preview_snapshot(root, mind):
    from operations_view import snapshot
    now=time.time();data=snapshot(root)
    data.update(at=now,observed_at=now-15,fresh=True,balance_credits=fixture_journal(now)['balance'],alerts=['로컬 예시 데이터입니다. 실제 시장 상태가 아닙니다.'],
        inventory=[unit(1,'rice','쌀 2kg · 화면 예시','C',5882,6362,'food',now-9000,now+500000),
                   unit(2,'snack','고구마스틱 · 화면 예시','B',2138,2580,'food',now-30000,now+90000),
                   unit(3,'snack','고구마스틱 · 화면 예시','B',2138,2580,'food',now-30000,now+90000),
                   unit(4,'tissue','크리넥스 24롤 · 화면 예시','B',12728,18765,'goods',now-7000,None),
                   unit(5,'soap','세탁세제 3L · 화면 예시','A',7100,9400,'goods',now-80000,None,available=False),
                   unit(6,'milk','우유 900ml · 화면 예시','A',1900,2600,'food',now-70000,now+9000)],
        workflow={'phase':'ready','restock_allowed':True},
        validation_batch={'enabled':True,'mode':'held-skus','max_held_skus':10,'max_units_per_sku':2,'held_units':6,
                          'held_sku_count':5,'remaining_units':4,'reason':'화면 예시'},
        supply_timing={'status':'estimated','open':False,'opens_at':now+600,'opens_at_local':now+1342,'closes_at_local':now+1522,
                       'seconds_until_open':452,'seconds_until_close':632,'local_minus_market_seconds':742},
        sales=[{'receipt_id':'fixture-sale-1','sku':'fixture-tissue','name':'크리넥스 24롤 · 화면 예시','units':1,'price':18765,
                'net_profit':5200,'at':now-4000}],
        replies=[{'at':now-40,'text':'고구마스틱 B등급 2,580크레딧에 2개 있습니다. (예시)','state':'completed'}],
        flow={'last':{'tool':'shop_evidence','at':now-200}},
        journal=fixture_journal(now),
        market_analyst={'at':now-120,'decided_at':now-80,'next_at':now+480,'note':'쌀은 상단 가격이 세 번 넘게 정산돼 올리자고 제안합니다. (예시)',
            'prices':[{'unit_id':'fixture-unit-1','name':'쌀 2kg · 화면 예시','grade':'C','before':6362,'price':7400,'reason':'절충 (예시)','at':now-80,'market_proposal':7900,'stance':'final'}],
            'talk':{'at':now-80,'note':'쌀은 절충, 휴지는 동의 (예시)',
                'proposal':[{'unit_id':'fixture-unit-1','name':'쌀 2kg · 화면 예시','price':7900,'before':6362,'reason':'같은 등급이 최근 7,900에 세 번 팔렸습니다. (예시)'},
                            {'unit_id':'fixture-unit-4','name':'크리넥스 24롤 · 화면 예시','price':19900,'before':18765,'reason':'A·B 모두 19,900 정산이 이어집니다. (예시)'}],
                'answer':[{'unit_id':'fixture-unit-1','name':'쌀 2kg · 화면 예시','price':6900,'stance':'counter','reason':'우리 쌀은 6,362에만 팔렸고 지난번 올린 가격은 3시간째 안 팔렸습니다. (예시)'},
                          {'unit_id':'fixture-unit-4','name':'크리넥스 24롤 · 화면 예시','price':19900,'stance':'agree','reason':'우리도 19,900에 20분 안에 두 번 팔았습니다. (예시)'}],
                'reply':[{'unit_id':'fixture-unit-1','name':'쌀 2kg · 화면 예시','price':7400,'reason':'세 가게가 7,900에 팔았으니 7,400까지는 가능합니다. (예시)'}],
                'final':[{'unit_id':'fixture-unit-1','name':'쌀 2kg · 화면 예시','price':7400,'before':6362,'stance':'final','reason':'7,400으로 절충합니다. (예시)'},
                         {'unit_id':'fixture-unit-4','name':'크리넥스 24롤 · 화면 예시','price':19900,'before':18765,'stance':'agree','reason':'동의 (예시)'}]},
            'advice':[{'sku':'fixture-tofu','name':'두부 · 화면 예시','reason':'4,200에 팔리고 도매는 2,500입니다. 파는 가게가 4곳뿐입니다. (예시)',
                       'expected_sale_price':4200,'min_grade':'B','at':now-120}]},
        plan={'valid':True,'at':now-500,'next_at':now+3100,'expires':now+6700,'budget':41980,'baseline_spent':8020,
              'targets':[{'sku':'fixture-eggs','name':'달걀 10구 · 화면 예시','kind':'food','list_price':7900,'qty':1,'max_total_credits':4500,
                          'pricing':{'expected_sale_price':5600},'basis':'customers','backers':{'town':0,'customer':2,'forum':1},
                          'other_shops':{'units':65,'shops':19},'reason':'서로 다른 손님 두 명이 달걀 재고를 물었습니다. 1개만 시험 매입합니다. (예시)',
                          'sources':[{'id':'fixture-inquiry-1','origin':'customer','excerpt':'달걀 10개짜리 있나요?'},
                                     {'id':'fixture-inquiry-2','origin':'customer','excerpt':'계란 한 판 가격 알려 주세요.'},
                                     {'id':'forum:1','origin':'forum','excerpt':'오늘 달걀 10구를 5,800크레딧에 샀어요.'}]},
                         {'sku':'fixture-salad','name':'샐러드 채소 1kg · 화면 예시','kind':'food','list_price':10900,'qty':1,'max_total_credits':5488,
                          'pricing':{'expected_sale_price':6540},'basis':'scarce','backers':{'town':2,'customer':0,'forum':0},
                          'scarcity':{'residents':2,'market_units':1,'market_shops':1},'other_shops':{'units':1,'shops':1},
                          'reason':'주민 두 명이 채소가 떨어졌다고 했고 다른 가게 한 곳만 1개를 갖고 있습니다. (예시)',
                          'sources':[{'id':'town:a','origin':'town','excerpt':'집에서 챙겨 먹을 샐러드 채소가 한참 떨어져 있네요.'},
                                     {'id':'town:b','origin':'town','excerpt':'두부랑 채소가 다 떨어져 가니 장은 봐야겠네.'}]},
                         {'sku':'fixture-tofu','name':'두부 · 화면 예시','kind':'food','list_price':6000,'qty':1,'max_total_credits':3360,
                          'pricing':{'expected_sale_price':4200},'basis':'market','market_pick':True,'backers':{'town':0,'customer':0,'forum':0,'market':1},
                          'other_shops':{'units':8,'shops':4},'reason':'4,200에 팔리고 도매는 2,500입니다. 파는 가게가 4곳뿐입니다. (예시)',
                          'sources':[{'id':'market:fixture-tofu','origin':'market','excerpt':'4,200에 팔리고 도매는 2,500입니다. 파는 가게가 4곳뿐입니다. (예시)'}]},
                         {'sku':'fixture-rice','name':'쌀 5kg · 화면 예시','kind':'food','list_price':20900,'qty':1,'max_total_credits':9321,
                          'pricing':{'expected_sale_price':11000},'basis':'sales','backers':{'town':0,'customer':1,'forum':2},
                          'other_shops':{'units':178,'shops':29},'reason':'B등급 거래가 잦은 생필품입니다. 많은 가게가 팔아서 싸게 나올 때만 삽니다. (예시)',
                          'sources':[{'id':'forum:2','origin':'forum','excerpt':'오늘 쌀 5kg을 11,500크레딧에 샀어요.'},
                                     {'id':'forum:3','origin':'forum','excerpt':'쌀 5kg 12,100크레딧, 결제서도 맞았습니다.'},
                                     {'id':'fixture-inquiry-3','origin':'customer','excerpt':'쌀 5kg 재고 있나요?'}]}],
              'remaining_targets':[{'sku':'fixture-eggs'},{'sku':'fixture-salad'},{'sku':'fixture-tofu'}]},
        marketing={'posts':[{'sku':'fixture-snack','status':'posted','post_id':123,'at':now-180}]},
        activity=[{'role':'analyst','action':'analyst_cycle','thought':'반복 문의 품목을 소량 후보로 선택했습니다. (예시)','ts':now-500},
                  {'role':'inventory','action':'shop_supply_quote','thought':'손님 문의가 반복된 쌀의 견적만 받습니다. (예시)','ts':now-1300},
                  {'role':'inventory','action':'shop_quote_evaluate','thought':'[harness] evaluate','ts':now-1290},
                  {'role':'inventory','action':'shop_purchase','thought':'예상 이익이 기준을 넘어 1개를 결제합니다. (예시)','ts':now-1270},
                  {'role':'shop','action':'reply','thought':'재고에 있는 고구마스틱의 등급과 가격을 안내합니다. (예시)','ts':now-40}],
        debugger_enabled=True)
    for role in data['roles']:
        role.update(connected=True,model='Claude Opus' if role['role'] in ('analyst','debugger','market','stock') else '교수님 Terra')
    return data


class PreviewMind:
    def __init__(self, root, model=None):
        self.root, self.model, self.app_tools = root, model, {}
        self.lock = threading.Lock()

    def record(self, action, thought):
        entry = {"mode": "local_chat_only" if self.model else "scripted_preview",
                 "ts": int(time.time()), "action": action, "thought": thought}
        with (self.root / "logs/react.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def deliver(self, event):
        threading.Thread(target=self.answer, args=(event,), daemon=True).start()
        return event

    def answer(self, event):
        if not self.lock.acquire(blocking=False):
            event.answer = {"reply": "이전 답변을 처리 중입니다. 잠시 뒤 다시 보내 주세요.", "state": "input_required"}
            event.done.set()
            return
        try:
            if self.model is None:
                info = self.app_tools.get("app_shopping_brief")
                result = info[1]({}) if info else {"status": "page_tool_not_connected"}
                self.record("app_shopping_brief", "고정 응답 미리보기에서 페이지 도구 연결 확인")
                reply = "[로컬 미리보기] 전달받은 구매 조건입니다. 실제 거래는 하지 않았습니다.\n" + json.dumps(result, ensure_ascii=False)
            else:
                config = json.loads((ROOT / "agent.json").read_text())
                messages = [
                    {"role": "system", "content": config["persona"] + "\n지금은 시장 미접속 로컬 대화 테스트다. "
                     "가능한 action은 reply(args.text에 한국어 답변), app_shopping_brief(args={})뿐이다. "
                     "도구·상품·재고·결제 결과를 만들어내지 말고, 구매 조건을 보려면 페이지 도구를 먼저 호출한다. "
                     "한 번에 thought/action/args JSON 하나만 답한다."},
                    {"role": "user", "content": event.text}]
                reply = None
                for _ in range(2):
                    raw = self.model.complete(messages, timeout=40)
                    decision = json.loads(raw)
                    self.record(decision["action"], decision["thought"])
                    if decision["action"] == "reply":
                        reply = decision["args"].get("text")
                        if not isinstance(reply, str) or not reply.strip():
                            raise ValueError("Empty model reply")
                        break
                    if decision["action"] != "app_shopping_brief":
                        raise ValueError("Market and forge actions are disabled in the local preview")
                    tool = self.app_tools.get("app_shopping_brief")
                    result = tool[1]({}) if tool else {"error": "Open the page before using its tool"}
                    messages.extend([{"role": "assistant", "content": raw},
                                     {"role": "user", "content": "Observation: " + json.dumps(result, ensure_ascii=False)}])
                if reply is None:
                    raise ValueError("Local chat step limit reached")
            event.answer = {"reply": reply, "state": "completed"}
        except Exception as error:
            self.record("preview_error", type(error).__name__)
            # CLI details remain in the model logs, not in the page or its tools.
            event.answer = {"reply": "로컬 대화 연결을 확인하지 못했습니다. Claude 로그인과 실행 로그를 확인해 주세요.", "state": "rejected"}
        finally:
            self.lock.release()
            event.done.set()


def create_app(root, *, use_model=False):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    (root / "logs").mkdir(exist_ok=True)
    (root / "app").symlink_to(ROOT / "app", target_is_directory=True)
    kit = load_kit()
    import miniapp
    miniapp.CALL_WAIT = 20  # Local chat stays within the SDK's 120 s request window.
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    model = None
    if use_model:
        from claude_model import ClaudeModel
        config = json.loads((ROOT / "agent.json").read_text())
        if config.get("llm", {}).get("base") == "market":
            raise ValueError("Market desk cannot serve offline chat. Use preview_app.py without --model for the fixture preview.")
        model = ClaudeModel(config)
    mind = PreviewMind(root, model)
    toolbox = type("EmptyToolbox", (), {"tools": {}})()
    web = miniapp.app(root, mind, toolbox, kit.Event, name="살림채움")

    async def preparation(_request):
        return JSONResponse({"mode": "claude" if use_model else "fixture", "market_connected": False,
                             "wallets_loaded": False, "forging_enabled": False})
    web.routes.insert(0, Route("/api/preparation", preparation))
    from management_app import attach
    mind.debugger = PreviewDebugger()
    attach(web, root, mind, preview=True, snapshot_fn=preview_snapshot)
    web.state.preview_mind = mind
    return web


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8814)
    parser.add_argument("--model", action="store_true", help="use Claude CLI for local chat only")
    args = parser.parse_args()
    root = ROOT / ".local" / run_id("preview")
    app = create_app(root, use_model=args.model)
    print(f"Local URL: http://127.0.0.1:{args.port}", flush=True)
    print("Mode:", "Claude chat only" if args.model else "scripted fixture (not LLM)", flush=True)
    print("No market registration, wallet, payment or tunnel.", flush=True)
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
