# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3(scripts/round4, 6741d85)은 한 줄도 고치지 않았다(그래서 이 제출에는 넣지 않았다).
# 이 파일이 키트를 불러온 뒤 아래 '[키트 수정·SUNGJINHO]' 주석이 달린 지점에서 함수를 바꿔 끼운다.
# 주석은 12/15 제출 때 덧붙였고, 코드는 마감 때 돌던 그대로다.
"""Track active A2A and mind work while the private operator drains R4."""

import base64
import hashlib
import json
import math
import re
import runpy
import sqlite3
import sys
import threading
from pathlib import Path
from contextvars import ContextVar
from functools import partial

DEPLOY = Path(__file__).resolve().parent
sys.path[:0] = [str(DEPLOY / "kit"), str(DEPLOY)]
import agent_kit
import maroo
import deep_review
import opening_compact
import opening_prompt
import structure_state

ACTIVITY = Path("/tmp/r4-activity/count")
DRAIN = Path("/run/r4-usage/drain")
lock = threading.Lock()
active = 0
model_tool_read = ContextVar("r4_model_tool_read", default=False)
model_inbox = ContextVar("r4_model_inbox", default=())
market_checked_inbox = ContextVar("r4_market_checked_inbox", default=False)
read_lock = threading.Lock()
checkout_audit_lock = threading.Lock()
COMPACT_TOKEN = re.compile(r"[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{8,}")
BAD_CHECKOUT = re.compile(r"(?:거절|거부)(?:됐|되)|결제되지\s*않|결제하지\s*못|not signed", re.I)
BAD_SIGNATURE = re.compile(
    r"(?:가게|상점|this shop|wallet).{0,14}(?:지갑)?.{0,8}(?:서명|signature).{0,26}"
    r"(?:맞지|확인되지|유효하지|아니|불일치|문제|검증되지|확인이\s*안)|"
    r"(?:서명|signature).{0,23}(?:가게|상점).{0,10}지갑.{0,14}아니|"
    r"서명\s*불일치|not signed by this shop", re.I,
)
BARE_RETRY = re.compile(r"^(?:(?:아까|지난번|방금|그)\s*)?(?:결제서|checkout(?:_jwt)?)\s*(?:를|을)?\s*"
                        r"(?:다시\s*(?:보내|발급|받)|재발급).{0,35}$", re.I)
RECOVERY_GUIDANCE = ("결제할 때는 buy에서 agent 이름만 지정해 주세요. 방금 받은 결제서가 자동으로 선택돼요."
                     " 결제서 문자열은 복사해 넣지 마세요.")
RETRY_APOLOGY = "지난 결제서로 불편을 드려 죄송해요."
MULTI_GUIDANCE = ("buy에서 agent 이름만 지정하면 첫 품목({sku}) 한 개를 선택합니다. "
                  "같은 답에서 다시 agent만 지정하면 같은 결제서가 선택되므로 한 번만 사용해 주세요. "
                  "나머지는 목록에서 해당 품목의 checkout_jwt를 선택해 결제하세요.")
CHECKOUT_TTL = 600
CURRENT_ARTIFACT = "r4-current-reply"
RECOVERY_APOLOGY = RETRY_APOLOGY + " 현재 재고로 확인한 새 결제서를 보내드렸어요."
SKU = re.compile(r"[GS][a-z0-9]{5,12}", re.I)


def count(change):
    global active
    with lock:
        active += change
        staging = ACTIVITY.with_suffix(".new")
        staging.write_text(str(active))
        staging.replace(ACTIVITY)


def wrap_app(*args):
    app = original_app(*args)

    async def tracked(scope, receive, send):
        if not (scope["type"] == "http" and scope["method"] == "POST"):
            return await app(scope, receive, send)
        count(1)
        try:
            if DRAIN.exists():
                await send(
                    {
                        "type": "http.response.start",
                        "status": 503,
                        "headers": [(b"retry-after", b"30")],
                    }
                )
                await send({"type": "http.response.body", "body": b""})
                return
            await app(scope, receive, send)
        finally:
            count(-1)

    return tracked


def has_supply_wake(description):
    return "r4_supply_wake" in description.replace(":", " ").split()


def supply_wake(mind, now):
    if "restock_directed" in mind.toolbox.tools:
        return None
    market = mind.toolbox.tools.get("market_check", {})
    if not market or "restock" not in mind.toolbox.tools:
        return None
    due = getattr(mind, "_r4_supply_wake", 0)
    if now < due:
        return due
    operation = "supply_tick" if has_supply_wake(market.get("description", "")) else "check"
    observation = mind.toolbox.call("market_check", {"op": operation})
    received = observation.get("result") if observation.get("ok") else None
    result = received if isinstance(received, dict) else {}
    target = result.get("next_wake_at")
    finished = agent_kit.time.time()
    if type(target) not in (int, float) or not math.isfinite(target) or not finished < target <= finished + 86400:
        target = finished + 60
    mind._r4_supply_wake = target
    purchase = result.get("buy_summary") or {}
    mind.step_log({"action": "market_check", "args": {"op": operation},
                   "observation": {"next_wake_at": target,
                                   "bought": result.get("bought", purchase.get("bought", 0)),
                                   "supply_reason": purchase.get("reason")}})
    return target


TARGET_LINE = re.compile(r"^\s*목표\s*재고\s*[:：]?\s*", re.I)
TARGET_ROW = re.compile(r"(.+?)\s+(\d{1,2})(?:개)?\s*$")


def parse_owner_targets(raw, items):
    names = {}
    for sku, row in items.items():
        for label in (sku, row.get("name")):
            if label:
                names.setdefault(str(label).casefold(), set()).add(sku)
    rows = {}
    for entry in re.split(r"[,\n;]", raw.strip()):
        part = TARGET_ROW.fullmatch(entry.strip())
        if part is None:
            raise ValueError("품목과 목표 수량을 확인해 주세요.")
        label, count = part.groups()
        choices = names.get(label.strip().casefold(), set())
        if len(choices) != 1 or not 0 <= int(count) <= 20:
            raise ValueError("카탈로그 SKU와 0~20개 수량을 써 주세요.")
        sku, = choices
        if sku in rows:
            raise ValueError("같은 SKU는 한 번만 써 주세요.")
        rows[sku] = int(count)
    if len(rows) > 24:
        raise ValueError("한 번에 24품목까지 등록할 수 있어요.")
    return [{"sku": sku, "qty": qty, "mode": "target"} for sku, qty in rows.items() if qty]


def owner_target_event(mind, event):
    if getattr(event, "kind", None) != "human":
        return False
    match = TARGET_LINE.match(event.text)
    if match is None:
        return False
    root = mind.root / "state"
    entry = mind.toolbox.tools.get("restock_directed", {})
    if entry.get("version", 0) < 10:
        text = "목표 재고 입고 실행기를 준비 중이에요. 승인 뒤 다시 보내 주세요."
    else:
        try:
            catalog = json.loads((root / "catalog_index.json").read_bytes())["items"]
            rows = parse_owner_targets(event.text[match.end():], catalog)
            opening_compact.save(root / "owner-buy-list.json", rows)
            text = f"목표 재고 {len(rows)}품목을 저장했어요. 다음 창에서 실재고를 뺀 부족분을 입고합니다."
            mind.step_log({"action": "owner_stock_target",
                           "observation": {"items": len(rows), "skus": [row["sku"] for row in rows]}})
        except ValueError as error:
            text = str(error) if not isinstance(error, json.JSONDecodeError) else "카탈로그를 읽지 못했어요. 잠시 뒤 다시 시도해 주세요."
        except (KeyError, OSError):
            text = "목표 목록을 저장하지 못했어요. 잠시 뒤 다시 시도해 주세요."
    mind.reply({"to": event.id, "text": text, "state": "completed"})
    return True


def read_gate(toolbox,name,reader,now):
    if not model_tool_read.get() or name not in toolbox.tools:
        return reader(toolbox,name)
    path=toolbox.root/"state/read-tool-window.json"
    with read_lock:
        try:seen=json.loads(path.read_bytes())
        except (OSError,ValueError):seen={}
        seen={k:v for k,v in seen.items() if type(v) in (int,float) and 0<=now-v<3600}
        if name in seen:
            return {"throttled":True,"tool":name,"retry_after":math.ceil(3600-(now-seen[name])),
                    "hint":"이 도구 설명의 인자와 호출 예로 바로 호출하세요."}
        result=reader(toolbox,name)
        seen[name]=now
        opening_compact.save(path,seen)
        return result


def inbox_run(mind,events,handler):
    token=model_tool_read.set(True)
    inbox=model_inbox.set(tuple(getattr(e,"kind","") for e in events))
    check=market_checked_inbox.set(False)
    try:return handler(mind,events)
    finally:
        market_checked_inbox.reset(check)
        model_inbox.reset(inbox)
        model_tool_read.reset(token)


def next_idle_wake(now,times):
    return min((max(now+2,x) for x in times if type(x) in (int,float) and math.isfinite(x)),default=now+1200)


def checked_state(path):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return {}


def guard_market_check(toolbox,name,args,call,now):
    if name!="market_check":
        return call(toolbox,name,args)
    op=(args or {}).get("op") if isinstance(args,dict) else None
    if op in ("refresh_prices","price_baseline","price_rollout"):
        return call(toolbox,name,args)
    path=toolbox.root/"state/quiet-market-check.json"
    memo=checked_state(path)
    home=checked_state(toolbox.root/"state/home-stock.json")
    start=home.get("window")
    opened=type(start) in (int,float) and 0<=now-start<180
    last=memo.get("checked_at",0)
    inbox=model_inbox.get()
    in_model=model_tool_read.get()
    if in_model and (market_checked_inbox.get() or now-last<1800 and not (
            "human" in inbox or "rule_change" in inbox or opened and last<start)):
        return {"ok":True,"result":{"skipped":"market_check_interval","retry_after":max(0,math.ceil(last+1800-now))}}
    result=call(toolbox,name,args)
    out=result.get("result") if isinstance(result,dict) and result.get("ok") else None
    if not isinstance(out,dict):return result
    if in_model:market_checked_inbox.set(True)
    memo["checked_at"]=now
    errors=out.get("errors") or {}
    if (isinstance(errors,dict) and errors.get("plan")=="KeyError" and type(out.get("sellable_units")) is int
            and out.get("미확정_건수")==0 and out.get("ledger_synced") is not False
            and isinstance(out.get("plan"),dict) and isinstance(out["plan"].get("owner_needs"),dict)):
        out["errors"]={k:v for k,v in errors.items() if k!="plan"}
        out["unrelated_note"]="기존 계획 오류 1건. 인증 재고와 현재 공급 계획을 사용했습니다."
        if now-memo.get("noted_at",0)>=3600:
            with (toolbox.root/"logs/market-check-notices.jsonl").open("a",encoding="utf-8") as h:
                h.write(json.dumps({"ts":int(now),"note":out["unrelated_note"]},ensure_ascii=False)+"\n")
            memo["noted_at"]=now
    opening_compact.save(path,memo)
    return result


def run_once(self, events):
    count(1)
    try:
        if not DRAIN.exists():
            if events:
                events = [event for event in events if not owner_target_event(self, event)]
                if not events:
                    return None
            if not events and opening_compact.opening_step(self, agent_kit):
                now=agent_kit.time.time()
                if now-getattr(self,"_r4_forum_tick",0)<10 and now>=getattr(self,"_r4_review_wake",0):
                    self._r4_review_wake=deep_review.run(self,agent_kit,now)
                return None
            if not events and opening_compact.stability_step(self,agent_kit.time.time()):
                return None
            target = (getattr(self, "_r4_supply_wake", None) if events
                      else supply_wake(self, agent_kit.time.time()))
            try:
                if events:return inbox_run(self,events,original_run)
                # Deterministic supply, price and publication timers still run above.
                # An idle timer alone must not start the model's general ReAct loop.
                self.wake_at=agent_kit.time.time()+1200
                return None
            finally:
                now=agent_kit.time.time()
                self.wake_at=next_idle_wake(now,[self.wake_at,target,
                    opening_compact.deferred_seed_at(self.root),opening_compact.home_wake_at(self.root),
                    opening_compact.stability_wake_at(self,now)])
        # Already-dispatched A2A and miniapp work must still get a response.
        if events:
            return inbox_run(self,events,original_run)
        self.wake_at = agent_kit.time.time() + 5
    finally:
        count(-1)


def signature_issue(text):
    return bool(BAD_CHECKOUT.search(text) and BAD_SIGNATURE.search(text))


def checkout_values(data):
    if isinstance(data, list):
        for row in data:
            yield from checkout_values(row)
    elif isinstance(data, dict):
        for key, value in data.items():
            if key == "checkout_jwt":
                yield value
            elif isinstance(value, (list, dict)):
                yield from checkout_values(value)


def signed_checkout(token, address, task):
    if not isinstance(token, str) or not COMPACT_TOKEN.fullmatch(token):
        return "invalid_encoding", None
    head, part, signature = token.split(".")
    def decode(value):
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    try:
        if json.loads(decode(head)).get("alg") != "EIP191":
            return "invalid_algorithm", None
        if not address or not maroo.verify_bytes(address, decode(signature), (head + "." + part).encode()):
            return "not_market_shop_signature", None
        data = json.loads(decode(part))
        if (data.get("task") != task or not isinstance(data.get("unit"), str)
                or not isinstance(data.get("item"), str) or type(data.get("price")) is not int):
            return "invalid_task_or_payload", None
        return "ok", hashlib.sha256(token.encode()).hexdigest()
    except (ValueError, TypeError, AttributeError):
        return "invalid_encoding", None


def checkout_audit(root, record):
    try:
        with checkout_audit_lock, (root / "state/checkout-delivery-audit.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def checkout_claim(token, digest):
    part = token.split(".")[1]
    payload = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    return {
        "digest": digest, "sku": payload["item"], "unit": payload["unit"],
        "grade": payload.get("claim"), "price": payload["price"], "iat": payload.get("iat"),
        "warranty_hours": payload.get("warranty_hours"),
    }


def remove_checkout(value):
    if isinstance(value, dict):
        return {k: remove_checkout(v) for k, v in value.items()
                if k not in ("checkout_jwt", "checkout_jwts", "quote", "receipt", "sig_seller")}
    if isinstance(value, list):
        return [remove_checkout(v) for v in value]
    if isinstance(value, str) and COMPACT_TOKEN.search(value):
        return "[결제서 문자열 가림]"
    return value


def disable_checkout_presentation(root, stamp, issue):
    marker=root/"state/p1-checkout-presentation.json"
    try:
        marker.replace(marker.with_name("p1-checkout-presentation.disabled.json"))
    except OSError:
        return
    checkout_audit(root, {"ts":stamp,"origin":"p1_presentation","result":issue,"count":0,"digests":[]})
    try:
        experiment=root/"state/experiments.jsonl"
        with checkout_audit_lock, experiment.open("a",encoding="utf-8") as handle:
            handle.write(json.dumps({"at":stamp,"kind":"p1_checkout_presentation","state":"disabled","reason":issue})+"\n")
    except OSError:
        pass


def conflicting_hold(root, offers, allowed, task, stamp):
    try:
        holds=json.loads((root/"state/checkout-reservations.json").read_bytes())
    except (OSError,ValueError):
        return False
    if not isinstance(holds,dict):
        return False
    for offer in offers:
        if offer["digest"] in allowed:
            continue
        hold=holds.get(offer["unit"])
        if isinstance(hold,dict) and hold.get("task") not in (task,None) and hold.get("until",0)>stamp:
            return True
    return False


FOOD_CERTIFICATE_NOTICE = re.compile(
    r"^(?:식품 확인서는 시장 원본|시장 확인서 원본의 등급란|현재 등급은 재고와 가게 서명 claim에)"
)


def attach_food_certificate_notice(reply, notice, offers, facts):
    if not notice:
        return reply
    food = [(offer["sku"], str(row.get("name") or "")) for offer, _ in offers
            if isinstance(row := facts.get(offer["digest"]), dict) and row.get("kind") == "food"]
    names = {name for _, name in food if name}
    food_skus = {sku for sku, _ in food}
    lines = reply.splitlines()
    for index, line in enumerate(lines):
        real_sku = food_skus.intersection(SKU.findall(line))
        has_price = bool(re.search(r"[0-9][0-9,]*\s*(?:원|credits)", line))
        if has_price and (any(name in line for name in names) or real_sku):
            return "\n".join([*lines[:index + 1], notice, *lines[index + 1:]])
    return reply


def customer_visible_reply(reply, recovered):
    if not isinstance(reply,str):
        return ""
    lines=[]
    for line in reply.splitlines():
        line=re.sub(r"^(?:[•·-]\s*)?[:：]\s*", "", line.strip()).strip()
        if (re.fullmatch(r"(?:있습니다|있어요|제시가 수락)[.!?]?", line)
                or line.startswith("구매할 품목과 결제 가능 재고")
                or FOOD_CERTIFICATE_NOTICE.search(line)):
            continue
        if not recovered and line.startswith(RETRY_APOLOGY):
            continue
        if re.fullmatch(r"이 상품의 결제 견적은 현재 제공하기 어렵습니다\.?",line):
            line="요청하신 조건에 맞는 판매 가능 재고는 지금 없습니다."
        if line:
            lines.append(line)
    return "\n".join(dict.fromkeys(lines))


def ordinary_checkout_hold_seconds(root):
    # SUNGJINHO: 119b, same accepted range as the ticket issuer.
    try:
        seconds = json.loads((root / "state/short-hold-119.json").read_bytes()).get("seconds")
    except (OSError, ValueError, AttributeError):
        return CHECKOUT_TTL
    return seconds if type(seconds) is int and 120 <= seconds <= CHECKOUT_TTL else CHECKOUT_TTL


def checkout_display_hold_seconds(root, data=None):
    # Match the actual unit hold where present, including reserved purchases and shorter shelf life.
    configured = ordinary_checkout_hold_seconds(root)
    if configured == CHECKOUT_TTL or not isinstance(data, dict):
        return configured
    try:
        token = data["checkout_jwt"]
        body = token.split(".")[1]
        claim = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        holds = json.loads((root / "state/checkout-reservations.json").read_bytes())
        hold = holds.get(claim["unit"])
        if (isinstance(hold, dict) and hold.get("task") == claim["task"]
                and type(hold.get("until")) in (int, float) and type(claim.get("iat")) in (int, float)):
            lease = int(hold["until"] - claim["iat"])
            if 0 < lease <= CHECKOUT_TTL:
                return lease
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError, OverflowError):
        pass
    return configured


def checkout_hold_notice(text, root, data=None):
    seconds = checkout_display_hold_seconds(root, data)
    if seconds == CHECKOUT_TTL:
        return text
    if seconds % 60 == 0:
        notice = f"결제서는 {seconds // 60}분간 유효합니다."
    else:
        notice = f"현재 재고 보류 시간은 {seconds}초입니다."
    return text.replace("결제서는 10분간 유효합니다.", notice)

def sequential_checkout(root, inquiry, stamp):
    """Resolve pending terms using only the server's original inquiry and task."""
    state = root / "state"
    tool = root / "tools/shop_checkout_one/logic.py"
    if not ((state / "one-checkout-134.json").is_file()
            or (state / "copy-warning-134.json").is_file()) or not tool.is_file():
        return None, inquiry
    action = runpy.run_path(str(tool))
    return action["narrow"], action["advance"](inquiry, state, stamp)



def sequential_checkout_response(narrow, inquiry, kept, reply, root, stamp):
    tickets = [{"sku": offer["sku"], "checkout_jwt": token} for offer, token in kept]
    view = {"reply": reply, "data": {"checkout_jwts": tickets}}
    changed = narrow(view, inquiry, root=root / "state", now=stamp)
    final_tokens = set(checkout_values(changed["data"]))
    return [(offer, token) for offer, token in kept if token in final_tokens], changed["reply"]



"""Measurement helpers embedded in the source candidates. No network or business state writes."""
import hashlib as _hashlib
import json as _json
import os as _os
import re as _re
import time as _time
from pathlib import Path as _Path
from uuid import uuid4 as _uuid4


def _audit_hash(value):
    if not isinstance(value,str) or not value:
        return None
    return _hashlib.sha256(value.encode()).hexdigest()[:32]


def _audit_reason(value):
    # Restrict codes to the vocabulary of local guards. Never store response bodies or raw messages.
    if isinstance(value,str) and _re.fullmatch(r"[a-z][a-z_0-9 ]{0,69}",value):
        return value.replace(" ","_")
    return "unclassified"


def _audit_sku(value):
    return value if isinstance(value,str) and _re.fullmatch(r"G[0-9a-fA-F]{8}",value) else None


def _audit_append(directory, event, **fields):
    try:
        line = _json.dumps(dict(v=1,event=event,recorded_ns=_time.time_ns(),**fields),
                           ensure_ascii=True,separators=(",",":")).encode() + b"\n"
        flags = _os.O_WRONLY | _os.O_APPEND | _os.O_CREAT | getattr(_os,"O_NOFOLLOW",0)
        fd = _os.open(_Path(directory)/"turn-decision-audit-v1.jsonl",flags,0o600)
        try:
            _os.write(fd,line)
        finally:
            _os.close(fd)
    except Exception:
        # Audit unavailability must never re-run or block a payment/issuance operation.
        pass



from collections import OrderedDict as _OrderedDict
from threading import Lock as _Lock

_prepared = _OrderedDict()
_prepared_lock = _Lock()


def _audit_checkout_turn(task):
    try:
        from checkout_turn_transport import current_server_turn
        obj=current_server_turn()
        if obj is not None and obj.task==task and obj.turn:
            return _audit_hash(obj.turn), sorted({s for line in obj.lines for s in line.get("skus",()) if _audit_sku(s)}),"native"
    except Exception:
        pass
    return _uuid4().hex, [], "local_invocation"


def _audit_candidates(root,task,trace,path,offers,verdict,kept,*,empty=None):
    try:
        turn,requested,origin=trace
        accepted={pair[0]["digest"] for pair in kept}
        checked=verdict if isinstance(verdict,dict) else {}
        policy=checked.get("rejected") or {}
        verification=(checked.get("verification") or {}).get("rejected") or {}
        allowed=set(checked.get("allow") or ())
        rows=[]
        for offer in offers:
            digest=offer["digest"]
            status="selected" if digest in accepted else "rejected"
            reason=None if status=="selected" else verification.get(digest) or policy.get(digest)
            if status=="rejected" and reason is None:
                reason="after_policy_selection" if digest in allowed else "scope_or_stock_unresolved"
            rows.append({"unit":_audit_hash(offer.get("unit")),"sku":_audit_sku(offer.get("sku")),
                         "digest":digest,"result":status,"first_rejection":_audit_reason(reason) if reason else None,
                         "policy_reason":_audit_reason(policy[digest]) if digest in policy else None})
        _audit_append(root/"state","response_candidates",task=_audit_hash(task),turn=turn,
                      turn_source=origin,requested=requested,path=path,units=rows,
                      first_rejection=_audit_reason(empty) if empty else None)
    except Exception:
        pass


def _audit_prepared(root,task,trace,path,answer,values):
    try:
        if not isinstance(answer,dict):return
        digests=tuple(sorted({_hashlib.sha256(v.encode()).hexdigest() for v in values(answer.get("data")) if isinstance(v,str)}))
        task_hash=_audit_hash(task)
        if digests and task_hash:
            key=task_hash,digests
            with _prepared_lock:
                turns=_prepared.setdefault(key,set())
                if len(turns)<2: turns.add(trace[0])
                _prepared.move_to_end(key)
                while len(_prepared)>1024: _prepared.popitem(last=False)
        _audit_append(root/"state","response_returned",task=task_hash,turn=trace[0],path=path,digests=digests)
    except Exception:
        pass


def _audit_published(directory,updater,parts,values):
    try:
        from google.protobuf.json_format import MessageToDict
        task_id=getattr(updater,"task_id",None) or getattr(updater,"_task_id",None)
        task_hash=_audit_hash(task_id)
        digests=set()
        for part in parts:
            if part.WhichOneof("content")=="data":
                doc=MessageToDict(part.data)
                digests.update(_hashlib.sha256(v.encode()).hexdigest() for v in values(doc) if isinstance(v,str))
        if not digests:return
        key=(task_hash,tuple(sorted(digests)))
        with _prepared_lock:
            # Multiple final artifacts/retries can reuse the same signature. No time-based attribution.
            turns=_prepared.get(key,set())
            turn=next(iter(turns)) if len(turns)==1 else None
        _audit_append(directory,"final_artifact_stored",task=task_hash,turn=turn,digests=sorted(digests),
                      attribution="unique" if turn else "missing_or_ambiguous")
    except Exception:
        pass



def checkout_response(answer, address, task, root, path, recovered=False, stamp=None, gate=None, request_text=None, turn_body=None, sequential=None):
    trace = _audit_checkout_turn(task)
    result = _checkout_response_impl(answer,address,task,root,path,recovered,stamp,gate,request_text,turn_body,sequential,trace)
    _audit_prepared(root,task,trace,path,result,checkout_values)
    return result


def _checkout_response_impl(answer,address,task,root,path,recovered,stamp,gate,request_text,turn_body,sequential,trace):
    if not isinstance(answer, dict):
        return answer
    presentation = request_text is not None
    data = answer.get("data")
    draft_reply = str(answer.get("reply") or "")
    notice = next((line.strip() for line in draft_reply.splitlines()
                   if FOOD_CERTIFICATE_NOTICE.search(line.strip())), "")
    reply = customer_visible_reply(draft_reply,recovered)
    tokens = list(dict.fromkeys(v for v in checkout_values(data) if isinstance(v, str)))
    malformed = any(not isinstance(v, str) for v in checkout_values(data))
    inline = isinstance(reply, str) and COMPACT_TOKEN.search(reply)
    if not (tokens or malformed or inline):
        _audit_candidates(root,task,trace,path,(),{},(),empty='no_candidate_from_issuer')
        if turn_body and (body := turn_body((), {})):
            return {**answer, "reply":body, "data":remove_checkout(data)}
        if recovered and isinstance(reply,str) and reply and not answer.get("defer"):
            return {**answer,"reply":RETRY_APOLOGY+"\n"+reply,"data":remove_checkout(data)}
        if not reply and answer.get("reply") and not answer.get("defer"):
            reply = "요청하신 조건에 맞는 판매 가능 재고는 지금 없습니다."
        return {**answer,"reply":reply,"data":remove_checkout(data)}
    stamp = int(stamp or agent_kit.time.time())
    safe = COMPACT_TOKEN.sub("[결제서 문자열 가림]", str(reply))
    checks = [signed_checkout(token, address, task) for token in tokens]
    bad = next((reason for reason, _ in checks if reason != "ok"), None)
    if malformed or not tokens:
        bad = "missing_or_malformed_artifact"
    if bad:
        _audit_candidates(root,task,trace,path,(),{},(),empty=bad)
        if presentation and bad == "not_market_shop_signature":
            disable_checkout_presentation(root,stamp,bad)
        checkout_audit(root, {"ts":stamp,"task":task,"origin":path,"count":0,
                              "result":bad,"digests":[],"recovered":False})
        return {"reply":"결제서를 확인하는 중입니다. 지금 구매할 품목을 말씀하시면 확인 후 다시 발급해 드릴게요.",
                "state":"input_required"}
    claim_reader = checkout_claim
    if turn_body:
        from adapter_checkout import capture_verified_claim
        claim_reader = capture_verified_claim
    offers = [claim_reader(token, digest) for token, (_, digest) in zip(tokens, checks)]
    verdict = gate(offers) if gate is not None else [o["digest"] for o in offers]
    facts = verdict.get("facts", {}) if isinstance(verdict, dict) else {}
    allowed = set(verdict.get("allow", ())) if isinstance(verdict, dict) else set(verdict)
    if presentation and conflicting_hold(root,offers,allowed,task,stamp):
        disable_checkout_presentation(root,stamp,"checkout_reservation_conflict")
    if isinstance(verdict, dict) and verdict.get("permission_source") == "r4_published_current_turn_v1":
        verified = {offer["digest"]: (offer, token) for offer, token in zip(offers, tokens)}
        kept = [verified[digest] for digest in dict.fromkeys(verdict["allow"])
                if digest in verified and (not presentation or digest in facts)]
    else:
        kept = [(o, token) for o, token in zip(offers, tokens) if o["digest"] in allowed
                and (not presentation or (o["digest"] in facts and
                     structure_state.p1_accepts_life({**facts[o["digest"]], "grade": o["grade"]},
                                                            request_text, stamp)))]
    if sequential:
        narrow, inquiry = sequential
        kept, safe = sequential_checkout_response(narrow, inquiry, kept, safe, root, stamp)
    _audit_candidates(root,task,trace,path,offers,verdict,kept)
    checkout_audit(root, {"ts":stamp,"task":task,"origin":path,"count":len(kept),
                          "result":"ok" if kept else "checkout_scope_or_stock_blocked",
                          "digests":[o["digest"] for o,_ in kept],
                          "skus":[o["sku"] for o,_ in kept],"pre_filter_count":len(offers),
                          "recovered":bool(recovered and kept)})
    cleaned = remove_checkout(data) if isinstance(data, dict) else {}
    current_turn_body = turn_body and isinstance(verdict, dict) and verdict.get("permission_source") == "r4_published_current_turn_v1"
    if current_turn_body:
        current_body = turn_body(kept, verdict)
        if current_body and not kept:
            return {**answer, "reply":current_body, "data":cleaned or None}
        safe = current_body
    remaining = {o["sku"] for o,_ in kept}
    discarded = {o["sku"] for o in offers} - remaining
    if discarded:
        safe = "\n".join(line for line in safe.splitlines()
                         if not discarded.intersection(SKU.findall(line)))
    if not kept:
        if presentation:
            safe = "\n".join(structure_state.p1_clean_offer_lines(
                safe, {o["sku"] for o in offers}, set(), request_text))
        names = []
        available = checked_state(root/"state/catalog_index.json") or {}
        items = available.get("items", {}) if isinstance(available,dict) else {}
        for offer in offers:
            fact = facts.get(offer["digest"]) or items.get(offer["sku"], {}) if isinstance(items,dict) else {}
            if isinstance(fact,dict):
                label = fact.get("name")
                if isinstance(label,str) and label.strip():
                    names.append(label.strip())
        requested = " · ".join(dict.fromkeys(names)) or "요청하신 품목"
        if isinstance(verdict, dict) and verdict.get("permission_source") == "r4_published_current_turn_v1":
            if verdict.get("purchase_requested"):
                report = "요청하신 조건에 맞는 결제서를 확인하지 못했습니다. 상품과 조건을 다시 확인해 주세요."
            else:
                report = "구매하실 품목을 고르시면 그 상품의 결제서를 요청해 주세요."
        else:
            report = f"{requested}: 요청하신 조건에 맞는 판매 가능 재고는 지금 없습니다."
        return {**answer, "reply":safe.rstrip()+"\n"+report if safe.strip() else report, "data":cleaned or None}
    cleaned["checkout_jwts"] = [{
        "sku":o["sku"], "unit":o["unit"], "price":o["price"], "confirmed_grade":o["grade"],
        "checkout_jwt":token
    } for o,token in kept]
    offer, token = kept[0]
    cleaned.update(checkout_jwt=token, quote={k:offer[k] for k in ("sku","unit","price")},
                   confirmed_grade=offer["grade"])
    guidance = RECOVERY_GUIDANCE if len(kept)==1 else MULTI_GUIDANCE.format(sku=offer["sku"])
    if presentation:
        draft = safe.splitlines() if current_turn_body else structure_state.p1_clean_offer_lines(
            safe, {o["sku"] for o in offers}, remaining, request_text)
        safe = structure_state.p1_compose(kept, facts, draft, request_text, stamp, recovered)
        safe = attach_food_certificate_notice(safe, notice, kept, facts)
        return {**answer, "reply":checkout_hold_notice(safe, root, cleaned), "data":cleaned}  # SUNGJINHO: 119b
    safe = attach_food_certificate_notice(safe, notice, kept, facts)
    if recovered:
        safe = RECOVERY_APOLOGY+"\n"+safe
    return {**answer,"reply":checkout_hold_notice(safe.rstrip()+"\n결제서는 10분간 유효합니다. "+guidance, root, cleaned),"data":cleaned}  # SUNGJINHO: 119b


def checkout_gate(toolbox, call, text, history, started, task=None):
    def verify(offers):
        previous = {hashlib.sha256(token.encode()).hexdigest()
                    for entry in history if isinstance(entry,dict) and "you" in entry
                    for token in checkout_values(entry.get("data")) if isinstance(token,str)}
        result = call(toolbox, "shop_checkout_guard", {
            "op":"guard", "text":text, "offers":offers, "started":int(started),
            "previous_digests":sorted(previous),
            **({"presentation":True, "task":task} if task is not None else {}),
        })
        checked = result.get("result") if result.get("ok") else None
        if task is not None:
            return checked if isinstance(checked,dict) else {}
        return checked.get("allow", []) if isinstance(checked,dict) else []
    return verify


CHECKOUT_TUCK_MARKER = Path("/round-4/state/tucked-checkout.json")
CHECKOUT_TUCK_KEYS = frozenset(("checkout_jwt", "checkout_jwts", "receipt", "sig_seller"))


def contains_checkout_secret(value):
    if isinstance(value, dict):
        return bool(CHECKOUT_TUCK_KEYS.intersection(value)) or any(map(contains_checkout_secret, value.values()))
    if isinstance(value, list):
        return any(map(contains_checkout_secret, value))
    return isinstance(value, str) and bool(COMPACT_TOKEN.search(value))


def checkout_artifact_parts(parts):
    """Split a final checkout artifact after all issuance and delivery checks."""
    if not CHECKOUT_TUCK_MARKER.is_file() or len(parts) != 1 or parts[0].WhichOneof("content") != "data":
        return parts

    from a2a.helpers import new_data_part
    from google.protobuf.json_format import MessageToDict

    data = MessageToDict(parts[0].data)
    token = data.get("checkout_jwt")
    if not isinstance(token, str) or not COMPACT_TOKEN.fullmatch(token):
        return parts

    digest = base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()).rstrip(b"=").decode()
    guide = {"signed_checkout": "attached",
             "how_to_pay": {"tool": "buy", "argument": "agent"},
             "note": "서명된 결제서를 첨부했습니다. buy에서 가게 이름만 지정해 주세요. 결제서 문자열을 직접 입력하지 마세요."}
    offer = {"valid_seconds": checkout_display_hold_seconds(CHECKOUT_TUCK_MARKER.parent.parent, data),
             "checkout_hash": digest}
    rest, checkout = {}, {}
    for key, value in data.items():
        if key in CHECKOUT_TUCK_KEYS or contains_checkout_secret(value):
            checkout[key] = value
        elif key in ("quote", "confirmed_grade"):
            offer[key] = value
        else:
            rest[key] = value
    if not rest:
        rest["checkout_count"] = len(data.get("checkout_jwts") or [token])
    return [new_data_part(guide), new_data_part(offer), new_data_part(rest), new_data_part(checkout)]


def attach_current_artifact():
    from a2a.helpers import new_data_part
    from a2a.server.tasks import TaskUpdater
    from a2a.types import TaskState

    store, update = TaskUpdater.add_artifact, TaskUpdater.update_status
    final_states = {
        TaskState.TASK_STATE_INPUT_REQUIRED, TaskState.TASK_STATE_COMPLETED,
        TaskState.TASK_STATE_REJECTED, TaskState.TASK_STATE_FAILED,
    }

    async def add(self, parts, artifact_id=None, name=None, metadata=None, append=None,
                  last_chunk=None, extensions=None):
        if name=="data":
            artifact_id, append, last_chunk = CURRENT_ARTIFACT, False, True
            self._r4_wrote_current = True
            parts = checkout_artifact_parts(parts)
        published = await store(self, parts, artifact_id=artifact_id, name=name, metadata=metadata,
                                append=append, last_chunk=last_chunk, extensions=extensions)
        if name == "data":
            _audit_published(Path("/round-4/state"),self,parts,checkout_values)
        return published

    async def status(self, state, message=None, timestamp=None, metadata=None):
        if state in final_states and not getattr(self, "_r4_wrote_current", False):
            await add(self,[new_data_part({"checkout_unavailable":True})],name="data")
        return await update(self,state,message,timestamp,metadata)

    # [키트 수정·SUNGJINHO] a2a TaskUpdater.add_artifact 교체: 결제서(data) 아티팩트를 현재 아티팩트 한 장으로 고정하고, 발행한 결제서를 state 감사 기록에 남긴다.
    TaskUpdater.add_artifact = add
    # [키트 수정·SUNGJINHO] a2a TaskUpdater.update_status 교체: 결제서 없이 작업이 끝나면 checkout_unavailable을 명시해 손님이 빈 응답을 받지 않게 한다.
    TaskUpdater.update_status = status


def last_signature_issue(root, customer, stamp):
    if not isinstance(customer, str) or not customer:
        return None
    try:
        with (root / "state/customer-inquiries.jsonl").open(encoding="utf-8") as infile:
            current = None
            for raw in infile:
                try:row = json.loads(raw)
                except ValueError:continue
                if (row.get("customer") == customer and stamp - 86400 <= row.get("ts", 0) <= stamp
                        and signature_issue(row.get("text") or "")):
                    current = row
            return current
    except OSError:
        return None


def recovery_sku(root, issue):
    codes = {sku[:1].upper()+sku[1:].lower() for sku in issue.get("skus",[]) if isinstance(sku,str) and SKU.fullmatch(sku)}
    if not codes:
        try:
            target = (root / "state/trades.sqlite3").resolve().as_uri()+"?mode=ro"
            with sqlite3.connect(target, uri=True, timeout=0.2) as db:
                row = db.execute("SELECT rows FROM handler_offers WHERE task=?", (issue.get("task"),)).fetchone()
            if row:
                codes = {u["sku"] for u in json.loads(row[0]) if isinstance(u.get("sku"),str) and SKU.fullmatch(u["sku"])}
        except (sqlite3.Error,OSError,ValueError,TypeError,AttributeError):
            pass
    if len(codes) == 1:
        return next(iter(codes))
    return None


WEAK_SHOP_REPLY = re.compile(
    r"가격을 아직 확인하지 못|재고나 결제 정보를 확인하는 중|확정하지 못해 결제서|"
    r"견적을 다시 확인해|하나씩 말씀해 주시면|요청하신 조건의 결제 가능 단위가 없습니다")
NO_CHECKOUT_REQUEST = re.compile(
    r"(?:결제서|checkout|서명).{0,20}(?:발급하지 말|보내지 말|필요 없)|"
    r"(?:환불|중복 송금|결제 취소).{0,18}(?:해\s*주|요청|부탁|처리)",re.I)
CALLBACK_NOTE = re.compile(
    r"지난번 찾으셨던\s+(.+?)(?:도\s+지금 있습니다|이\s+지금 있습니다)"
    r"|지난번 찾으신\s+(.+?)(?:도\s+들어왔어요|\s+찾으셨죠)")
CALLBACK_FAMILIES = (
    ("계란","달걀","유정란","난각번호"),
    ("김치","알타리"),
    ("두부","실큰두부","사토노유키"),
    ("콩나물","숙주"),
    ("쌈채소","쌈야채","상추","깻잎"),
    ("취나물","시금치","나물"),
    ("가자미","고등어","생선"),
    ("요거트","요구르트"),
    ("우유","두유"),
    ("생수","먹는샘물"),
)
OLDER_CONTEXT = re.compile(r"지난번|이전에|저번|아까|방금(?:은|에는)")
ALTERNATIVE_LINE = "같은 용도의 다른 상품이나 포장도 괜찮으시면 대체품을 확인해 드릴게요."
EMPTY_SHOP_REPLY = "지금 문의하신 조건으로 판매 가능한 재고를 확인하지 못했습니다. " + ALTERNATIVE_LINE
PRICE_RESCUE_AT = 1795586400

def shopping_key(text):
    return re.sub(r"[^가-힣a-z0-9]", "", text.casefold())

def sought_by_name(name, message):
    avoided=re.compile(r"(?:은|는|을|를)?(?:말고|제외|필요없|됐|안사|사지않|이미샀)")
    return any(not avoided.match(message[m.end():]) for m in re.finditer(re.escape(name),message))

def current_memory_reply(answer, question, scope):
    if not isinstance(answer,dict):
        return answer
    message=answer.get("reply")
    if not isinstance(message,str) or not message.strip():
        return answer
    current=[part for part in re.split(r"[.!?。\n]",question) if not OLDER_CONTEXT.search(part)]
    wanted=shopping_key(" ".join(current)) if current else ""
    named={x.casefold() for x in scope.get("named_skus",())}
    lines=[]
    for line in message.splitlines():
        phrase=CALLBACK_NOTE.search(line)
        if phrase:
            title=phrase[1] or phrase[2]
            codes={x.casefold() for x in SKU.findall(title)}
            parts=shopping_key(title)
            alias=re.findall(r"실큰두부|콩나물|흙당근|쌈채소|총각김치|유정란|자반고등어|취나물|시금치",parts)
            same=(len(parts)>=4 and sought_by_name(parts,wanted) or bool(codes&named)
                  or any(sought_by_name(t,wanted) for t in alias))
            if not same and wanted:
                same=any(any(t in parts for t in family) and any(sought_by_name(t,wanted) for t in family)
                         for family in CALLBACK_FAMILIES)
            if not same:
                continue
        lines.append(line)
    return {**answer,"reply":"\n".join(lines).strip()}

def recover_shop_reply(toolbox,call,args,scope,answer,stamp):
    if not isinstance(answer,dict):
        answer={}
    text=str(args.get("text") or "")
    answer=current_memory_reply(answer,text,scope)
    message=str(answer.get("reply") or "").strip()
    data=answer.get("data")
    if any(isinstance(token,str) for token in checkout_values(data)):
        return {**answer,"reply":message or "현재 판매 가능한 상품의 결제서를 보내드렸습니다."}
    scope_known=bool(scope.get("scope_skus"))
    weak=bool(WEAK_SHOP_REPLY.search(message))
    if (scope_known and (not message or weak) and not NO_CHECKOUT_REQUEST.search(text)
            and getattr(toolbox,"tools",{}).get("shop_reply_recovery")):
        blocked=any(r.get("reason")=="grade_price_order" and stamp-1800<=r.get("ts",0)<=stamp
                    for r in structure_state.recent_jsonl(toolbox.root/"state/checkout-blocks.jsonl",128000))
        alternate=call(toolbox,"shop_reply_recovery",
                       {"task_id":args["task_id"],"text":text,"scope":scope,
                        "relax":stamp>=PRICE_RESCUE_AT and blocked})
        alt=alternate.get("result") if isinstance(alternate,dict) and alternate.get("ok") else None
        if isinstance(alt,dict) and str(alt.get("reply") or "").strip():
            if not any(checkout_values(alt.get("data"))) and ALTERNATIVE_LINE not in alt["reply"]:
                alt={**alt,"reply":alt["reply"]+"\n"+ALTERNATIVE_LINE}
            return alt
    if not message:
        if answer.get("defer") and not scope_known:
            return answer
        return {**answer,"reply":EMPTY_SHOP_REPLY,"state":"input_required","defer":False}
    if weak and not NO_CHECKOUT_REQUEST.search(text) and ALTERNATIVE_LINE not in message:
        return {**answer,"reply":message+"\n"+ALTERNATIVE_LINE}
    return answer


def checkout_tool_call(toolbox, name, args, call, stamp, *, binding=None, current_turn=None):
    from checkout_turn_transport import checkout_transport
    with checkout_transport(binding.current if binding else current_turn, binding):
        return _checkout_tool_call(toolbox, name, args, call, stamp, binding)


def _checkout_tool_call(toolbox, name, args, call, stamp, binding):
    direct = (isinstance(args,dict) and isinstance(args.get("task_id"),str)
              and name == toolbox.handler("a2a"))
    if not direct:
        return call(toolbox,name,args)
    inquiry = args
    narrow, resolved = sequential_checkout(toolbox.root, inquiry, stamp)
    if resolved is not inquiry:
        args = {**args, "text": resolved["text"]}
    finish = partial(checkout_response, sequential=(narrow, resolved)) if narrow else checkout_response
    text = str(args.get("text") or "")
    bare_retry = bool(BARE_RETRY.fullmatch(text))
    issue = last_signature_issue(toolbox.root,args.get("claimed_from"),stamp) if bare_retry else None
    retry = signature_issue(text) or bool(issue and bare_retry)
    if issue and BARE_RETRY.fullmatch(text) and (sku := recovery_sku(toolbox.root,issue)):
        args = {**args,"text":text+" "+sku}
    use_scope = bool(getattr(toolbox,"tools",{}).get("shop_checkout_guard"))
    presentation = use_scope and (toolbox.root/"state/p1-checkout-presentation.json").is_file()
    gate = checkout_gate(toolbox,call,text,args.get("history") or [],stamp,
                         args["task_id"] if presentation else None) if use_scope else None
    scope = {}
    if use_scope and text.strip():
        found=call(toolbox,"shop_checkout_guard",{"op":"scope","text":text})
        scope=found.get("result") if found.get("ok") else {}
        if not isinstance(scope,dict):scope={}
        elif "scope_skus" in scope:scope={**scope,"authenticated":True}
        named=scope.get("named_skus") or []
        if binding is None and len(named)==1 and set(named)==set(scope.get("scope_skus") or []):
            structured=args.get("data")
            if not isinstance(structured,dict):structured={}
            args={**args,"data":{**structured,"sku":named[0]},
                  "text":str(args.get("text",""))+" "+named[0]}
    if binding and resolved is inquiry and binding.native_text != text:
        args = {**args, "text": binding.native_text}
    out = call(toolbox,name,args)
    if not isinstance(out,dict) or not out.get("ok"):
        if not scope.get("scope_skus"):
            return out
        out={"ok":True,"result":{}}
    answer=out.get("result") if binding else recover_shop_reply(toolbox,call,inquiry,scope,out.get("result"),stamp)
    recovered = retry and not any(RETRY_APOLOGY in str(x.get("you") or "") for x in args.get("history",[]) if isinstance(x,dict))
    address = toolbox.ctx.get("addresses",{}).get("shop")
    if binding:
        result=binding.publish(finish, answer, address, toolbox.root, "a2a_handler", stamp, text, recovered, gate)
    else:
        result=finish(answer,address,args["task_id"],toolbox.root,"a2a_handler",
                             recovered,stamp,gate,text if presentation else None)
    if isinstance(result,dict) and not result.get("reply") and not result.get("defer"):
        result={**result,"reply":EMPTY_SHOP_REPLY,"state":"input_required"}
    if use_scope and isinstance(result,dict):
        try:structure_state.record_inquiry(toolbox.root,inquiry,result,scope,stamp)
        except (OSError,ValueError,TypeError):pass
    return {**out,"result":result}


def guarded_reply(mind, args, call, stamp, guard_call=None, *, binding=None, current_turn=None):
    from checkout_turn_transport import checkout_transport
    with checkout_transport(binding.current if binding else current_turn, binding):
        return _guarded_reply(mind, args, call, stamp, guard_call, binding)


def _guarded_reply(mind, args, call, stamp, guard_call, binding):
    ev = mind.pending.get(str(args.get("to")))
    if ev is None or ev.kind != "a2a":
        return call(mind,args)
    record = {"reply":args.get("text"),"data":args.get("data"),"state":args.get("state")}
    raw=ev.text.partition("\n(your handler tool")[0]
    claimed=re.search(r"says it is '([^']+)'",str(ev.frm))
    row_args={"text":raw,"task_id":ev.task,"history":ev.history,
              "claimed_from":claimed[1] if claimed else ""}
    narrow, resolved = sequential_checkout(mind.root, row_args, ev.at)
    finish = partial(checkout_response, sequential=(narrow, resolved)) if narrow else checkout_response
    effective = resolved["text"]
    if guard_call and resolved is not row_args and not any(checkout_values(record.get("data"))):
        # B can return its clarification before the reply bridge receives the raw follow-up.
        # Re-enter the existing handler with the server-resolved terms, then run the same final guard.
        handler_args = {**row_args, "text": effective}
        issued = guard_call(mind.toolbox, mind.toolbox.handler("a2a"), handler_args)
        answer = issued.get("result") if isinstance(issued, dict) and issued.get("ok") else None
        if isinstance(answer, dict) and str(answer.get("reply") or "").strip():
            record = answer
    presentation = guard_call and (mind.root/"state/p1-checkout-presentation.json").is_file()
    gate=checkout_gate(mind.toolbox,guard_call,effective,ev.history,ev.at,
                       ev.task if presentation else None) if guard_call else None
    if guard_call:
        scope=guard_call(mind.toolbox,"shop_checkout_guard",{"op":"scope","text":effective})
        checked=scope.get("result") if scope.get("ok") else {}
        if not isinstance(checked,dict):checked={}
        if "scope_skus" in checked:checked={**checked,"authenticated":True}
        if binding is None:
            record=recover_shop_reply(mind.toolbox,guard_call,resolved,checked,record,stamp)
    elif not str(record.get("reply") or "").strip():
        record={**record,"reply":EMPTY_SHOP_REPLY,"state":"input_required"}
    if binding:
        updated=binding.publish(finish, record, mind.toolbox.ctx.get("addresses",{}).get("shop"),
                                mind.root, "model_reply", stamp, effective, signature_issue(raw), gate)
    else:
        updated=finish(record,mind.toolbox.ctx.get("addresses",{}).get("shop"),
                              ev.task,mind.root,"model_reply",signature_issue(raw),stamp,gate,
                              effective if presentation else None)
    if guard_call and isinstance(updated,dict):
        try:structure_state.record_inquiry(mind.root,row_args,updated,checked,stamp)
        except (OSError,ValueError,TypeError):pass
    return call(mind,{**args,"text":updated.get("reply"),"state":updated.get("state"),"data":updated.get("data")})


def tool_faces_127(tools, path=Path('/round-4/state/tool-faces-127.json')):
    try:
        settings=json.loads(path.read_bytes())
        names=settings['tools']
        if len(names)!=10 or len(set(names))!=10:
            return tools
        rows=[line for line in tools.splitlines() if line.startswith('- ')]
        visible=[line for line in rows if line.split(' ',2)[1] in names]
        if len(visible)!=10:
            return tools
        return '\n'.join((*visible,f'부품 {len(rows)-len(visible)}개(얼굴 도구가 불러 씀, read_tool로 열람 가능)'))
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        return tools


def stable_context(context):
    identity, sep, tail = context.partition("\n\nMarket: ")
    stamp, next_sep, rules = tail.partition("\n\nYour goal: ")
    instructions, entities_sep, live = rules.partition("\n\nThe market's entities ")
    directory, tools_sep, tools_notes = live.partition("\n\nYour tools:\n")
    tools, notes_sep, notes = tools_notes.partition("\n\nYour notes:\n")
    if not all((sep, next_sep, entities_sep, tools_sep, notes_sep)):
        return context
    forge_tools, app_sep, app_tools = tools.partition("\n\nTools your app gives you ")
    return (
        identity + next_sep + instructions + tools_sep + tool_faces_127(forge_tools) + app_sep + app_tools
        + sep + stamp + entities_sep + directory + notes_sep + notes
    )


def attach_activity(activity, drain):
    global ACTIVITY, DRAIN, original_app, original_run
    ACTIVITY, DRAIN = activity, drain
    count(0)
    original_app = agent_kit.agent_app
    original_run = agent_kit.Mind.run_once
    # [키트 수정·SUNGJINHO] agent_kit.agent_app 교체: A2A 요청을 감싸 처리 중 작업 수를 세고, 서버 교체(drain) 때 진행 중 대화를 끊지 않는다.
    agent_kit.agent_app = wrap_app
    # [키트 수정·SUNGJINHO] agent_kit.Mind.run_once 교체: 한 바퀴마다 활동 수를 세고, drain 중에는 새 일을 받지 않으며 주인 대상 이벤트를 걸러낸다.
    agent_kit.Mind.run_once = run_once
    original_read=agent_kit.Toolbox.read
    # [키트 수정·SUNGJINHO] agent_kit.Toolbox.read 교체: 모델이 같은 도구 코드를 한 시간 안에 반복해 읽지 않게 막는다(read_gate).
    agent_kit.Toolbox.read=lambda toolbox,name:read_gate(toolbox,name,original_read,agent_kit.time.time())


def attach_booking_delivery():
    """Put a newly verified checkout on a buyer's existing, waiting A2A task."""
    import asyncio
    from collections import OrderedDict
    import threading
    from uuid import uuid4

    from a2a.helpers import new_data_part, new_text_part
    from a2a.server.tasks import InMemoryTaskStore
    from a2a.types import Artifact, Message, Role, TaskState

    latest = OrderedDict()
    scheduled = set()
    mutex = threading.Lock()
    previous_save = InMemoryTaskStore.save
    previous_call = agent_kit.Toolbox.call

    async def save(store, task, context):
        await previous_save(store, task, context)
        with mutex:
            latest[task.id] = (store, context, asyncio.get_running_loop())
            latest.move_to_end(task.id)
            while len(latest) > 500:
                latest.popitem(last=False)

    def waiting(task):
        return task is not None and task.status.state == TaskState.TASK_STATE_INPUT_REQUIRED and any(
            "예약을 기록했습니다" in part.text for part in task.status.message.parts
            if part.WhichOneof("content") == "text")

    async def add_checkout(box, task_id, skus, store, context):
        current = await store.get(task_id, context)
        if not waiting(current):
            return
        saved = current.SerializeToString()
        text = "확정 예약 입고 결제서 " + " ".join(sorted(skus))
        args = {"task_id":task_id, "context_id":current.context_id, "text":text,
                "data":{}, "history":[]}
        out = await asyncio.to_thread(previous_call,box,"shop_handler",args)
        answer = (out.get("result") or {}) if out.get("ok") else {}
        data = answer.get("data") or {}
        offers = data.get("checkout_jwts") or []
        wanted = "예약하신 상품이 입고됐습니다."
        if (not offers or not any(x.get("sku") in skus for x in offers)
                or wanted not in str(answer.get("reply") or "")):
            return
        current = await store.get(task_id,context)
        if not waiting(current) or current.SerializeToString()!=saved:
            return
        updated=type(current)()
        updated.CopyFrom(current)
        existing=[x for x in updated.artifacts if x.artifact_id!=CURRENT_ARTIFACT]
        del updated.artifacts[:]
        updated.artifacts.extend(existing)
        updated.artifacts.append(Artifact(artifact_id=CURRENT_ARTIFACT,name="data",
                                          parts=checkout_artifact_parts([new_data_part(data)])))
        message=Message(message_id=str(uuid4()),role=Role.ROLE_AGENT,task_id=task_id,
                        context_id=updated.context_id,parts=[new_text_part(answer["reply"])])
        updated.status.message.CopyFrom(message)
        await save(store,updated,context)

    def called(box, name, args):
        result=previous_call(box,name,args)
        if name!="restock_directed" or not result.get("ok") or not isinstance(result.get("result"),dict):
            return result
        all_ready={}
        for row in result["result"].get("reservations_ready",[]):
            if row.get("status")=="ready" and row.get("task") and row.get("sku"):
                all_ready.setdefault(row["task"],set()).add(row["sku"])
        for task,skus in all_ready.items():
            with mutex:
                record=latest.get(task)
                if not record or task in scheduled:
                    continue
                scheduled.add(task)
            store,context,loop=record
            if loop.is_closed():
                with mutex:
                    scheduled.discard(task)
                continue
            job=add_checkout(box,task,skus,store,context)
            try:
                future=asyncio.run_coroutine_threadsafe(job,loop)
            except RuntimeError:
                job.close()
                with mutex:
                    scheduled.discard(task)
                continue
            def release(done, task=task):
                with mutex:
                    scheduled.discard(task)
                if not done.cancelled() and done.exception():
                    checkout_audit(box.root,{"ts":int(agent_kit.time.time()),
                                   "origin":"reservation_delivery","result":"task_update_failed"})
            future.add_done_callback(release)
        return result

    # [키트 수정·SUNGJINHO] a2a InMemoryTaskStore.save 교체: 손님의 대기 중 A2A 작업에 새로 확인된 결제서를 이어 붙여 전달한다(예약 배달).
    InMemoryTaskStore.save = save
    # [키트 수정·SUNGJINHO] agent_kit.Toolbox.call 1차 교체: restock_directed가 예약 준비를 끝내면 해당 손님 작업으로 결제서 배달을 건다.
    agent_kit.Toolbox.call = called

def attach():
    attach_current_artifact()
    attach_activity(ACTIVITY, DRAIN)
    opening_compact.attach_product_extractor(agent_kit)
    previous_call=agent_kit.Toolbox.call
    from r4_customer_runtime import CustomerRuntime, prepare, invoke
    customer_cards=CustomerRuntime(Path("/round-4/state"))
    customer_cards.start()
    def tool_call(toolbox,name,args):
        now=agent_kit.time.time()
        if name in ("shop_handler","shop_quote","shop_fulfill","forum_post","restock_directed","market_check"):
            try:structure_state.maintain_prices(toolbox.root,now)
            except (OSError,ValueError,TypeError):pass
        profile=prepare(customer_cards,toolbox,name,args,now)
        def dispatch(box,n,a):
            route=profile if n==name else None
            return guard_market_check(box,n,a,lambda b,t,v:invoke(previous_call,b,t,v,route),now)
        from checkout_runtime_binding import configured_binding
        binding = configured_binding(toolbox, name, args, int(now))
        result=checkout_tool_call(toolbox,name,args,dispatch,now,binding=binding)
        if profile:
            customer_cards.exposures.put({"at":now,"variant":profile["variant"],"arm":profile["arm"],
                                          "task":args["task_id"],"customer":args["claimed_from"]})
        return result
    # [키트 수정·SUNGJINHO] agent_kit.Toolbox.call 2차 교체: 결제서 도구 호출에 규칙 바인딩·시장 확인 가드·손님 카드 실험 기록을 끼운다. LLM은 결제서를 더하기만 하고, 규칙이 낸 값은 못 바꾼다.
    agent_kit.Toolbox.call=tool_call
    attach_booking_delivery()
    previous_reply=agent_kit.Mind.reply
    def current_reply(mind,args):
        from checkout_runtime_binding import configured_binding
        event = mind.pending.get(str(args.get("to")))
        now = agent_kit.time.time()
        binding = getattr(event, "checkout_binding", None)
        if event is not None and event.kind == "a2a" and binding is None:
            raw = event.text.partition("\n(your handler tool")[0]
            binding = configured_binding(mind.toolbox,mind.toolbox.handler("a2a"),
                                         {"task_id":event.task,"text":raw,"history":event.history},int(now))
            event.checkout_binding = binding
        return guarded_reply(mind,args,previous_reply,now,previous_call,binding=binding)
    # [키트 수정·SUNGJINHO] agent_kit.Mind.reply 교체: 답장이 규칙이 낸 결제서와 어긋나지 않게 guarded_reply를 거친다.
    agent_kit.Mind.reply=current_reply
    previous_context = agent_kit.Mind.context

    def context(mind, events):
        return stable_context(previous_context(mind, events))

    # [키트 수정·SUNGJINHO] agent_kit.Mind.context 교체: 모델에 주는 문맥 조각을 고정 순서로 다시 배열한다(stable_context).
    agent_kit.Mind.context = context


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        attach()
        opening_prompt.attach(agent_kit)
    agent_kit.main()
