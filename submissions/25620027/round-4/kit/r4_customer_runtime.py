# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Refresh customer cards on a background thread and read them without request I/O."""
from __future__ import annotations

import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
from threading import Event, Thread
import time


ID = re.compile(r"[가-힣A-Za-z]{1,24}-[0-9a-f]{4}",re.I)
AGE = 7*86400
POLL = 5
LIFE = re.compile(r"(?:소비|유통)\s*기한.{0,24}?(\d{1,3})\s*(일|시간)\s*(?:이상|정도|넘)",re.I)
RECOVERY = re.compile(r"환불|중복 송금|결제 취소|서명.{0,18}(?:아니|거절|실패|맞지|불일치)|not signed",re.I)
NO_OFFER = re.compile(r"(?:결제서|체크아웃|checkout(?:_jwt)?).{0,14}(?:발급하지|보내지|필요 없)|주문\s*취소|(?:이번엔|이번에는)\s*(?:구매하지\s*않|사지\s*않)",re.I)


class CustomerRuntime:
    def __init__(self, state):
        self.state=Path(state)
        self.view=({}, {})
        self.versions={}
        self.stop=Event()
        self.exposures=SimpleQueue()
        self.worker=Thread(target=self.watch,name="r4-customer-card-refresh",daemon=True)

    @staticmethod
    def read(path):
        try:
            value=json.loads(path.read_bytes())
            return value if isinstance(value,dict) else {}
        except (OSError,ValueError):
            return {}

    def start(self):
        self.refresh()
        self.worker.start()

    def refresh(self):
        index=self.read(self.state/"customer-cards.index.json")
        prior,_=self.view
        cards={}
        versions={}
        for name in index.get("by_customer",{}):
            if not ID.fullmatch(name):
                continue
            file=self.state/"customer-cards"/(name+".json")
            try:
                version=file.stat().st_mtime_ns
            except OSError:
                continue
            card=prior.get(name) if self.versions.get(name)==version else self.read(file)
            if not card or card.get("id")!=name:
                continue
            versions[name]=version
            cards[name]=card
        self.view=(cards,{**self.read(self.state/"response-experiments.json"),"card_at":index.get("at",0)})
        self.versions=versions
        if cards:
            target=self.state/"customer-cache-health.json"
            temporary=target.with_suffix(f".{os.getpid()}.tmp")
            try:
                temporary.write_text(json.dumps({"at":time.time(),"cards":len(cards),"source_at":index.get("at"),
                                                "read_path":"memory"})+"\n",encoding="utf-8")
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)

    def watch(self):
        while not self.stop.wait(POLL):
            try:
                self.flush()
                self.refresh()
            except (OSError,ValueError,TypeError,AttributeError):
                pass

    def flush(self):
        events=[]
        while True:
            try:events.append(self.exposures.get_nowait())
            except Empty:break
        if events:
            with (self.state/"response-exposures.jsonl").open("a",encoding="utf-8") as stream:
                for row in events:
                    stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")

    def profile(self, customer, question, now):
        cards,settings=self.view
        card=cards.get(customer)
        if not card or not settings:
            return None
        if (not settings.get("enabled") or now<settings.get("starts_at",0)
                or not -30<=now-settings.get("card_at",0)<=300 or RECOVERY.search(question) or NO_OFFER.search(question)):
            return None
        rules=settings.get("variants",{})
        options={}
        arms=card.get("arms",{})
        conds=card.get("conds",{})
        needs_life = (now-conds.get("life",{}).get("last_ts",0)<=AGE
                      or bool(LIFE.search(question)))
        avoids_c=card.get("never_c") or now-conds.get("noC",{}).get("last_ts",0)<=AGE
        v1=rules.get("V1")
        v3=rules.get("V3")
        roster=settings.get("v3_roster",{})
        if v3 in ("test","on") and customer in roster:
            arm=arms.get("V3") if v3=="test" else "B"
            if card.get("never_c"):
                return {"variant":"V3","arm":arm,"inventory_filter":True,"hide_c":True}
            if card.get("c_tolerant") and not (avoids_c or needs_life):
                return {"variant":"V3","arm":arm,"inventory_filter":arm=="B","prefer_c":arm=="B"}
        if v1 in ("test","on") and (avoids_c or needs_life):
            if v1=="test" and arms.get("V1")!="B":
                return {"variant":"V1","arm":"A","inventory_filter":False}
            match=LIFE.search(question)
            min_life=int(match[1])*(86400 if match[2]=="일" else 3600) if match else (12*3600 if needs_life else 0)
            options={"variant":"V1","arm":"B","inventory_filter":True,
                     "hide_c":True,"earliest_expiry":now+min_life,"prefer_long_life":True}
        return options or None


def prepare(runtime,toolbox,name,args,now):
    if (not isinstance(args,dict) or "shop_stock_delivery" not in getattr(toolbox,"tools",{})
            or not isinstance(args.get("task_id"),str) or name!=toolbox.handler("a2a")):
        return None
    customer=args.get("claimed_from")
    if not isinstance(customer,str) or not ID.fullmatch(customer):
        return None
    return runtime.profile(customer,str(args.get("text") or ""),now)


def invoke(previous,box,name,args,profile):
    if not profile or not profile.get("inventory_filter"):
        return previous(box,name,args)
    result=previous(box,"shop_stock_delivery",{**args,"op":"personalized","r4_customer_profile":profile})
    if isinstance(result,dict) and result.get("ok") and (result.get("result") or {}).get("reply"):
        return result
    return {"ok":True,"result":{"reply":"어떤 품목을 찾으시는지 한 번 더 말씀해 주세요.",
                                "state":"input_required"}}
