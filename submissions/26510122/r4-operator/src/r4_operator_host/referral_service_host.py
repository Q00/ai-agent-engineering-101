"""Bind the forged service and supply public partner evidence to the one customer model."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
import secrets

SCHEMA="r4.referral.v1"
FILES={"logic.py","test.py","permission.yml","forge.json"}
PERMISSION={"network":["market.ourolabs.ai","rpc-testnet.maroo.io"],"write":["state/r4-referrals"],
            "identity":["shop"],"wallet":["sign"],"pay_limit":0,"timeout":15}


def service_request(data):
    return isinstance(data,dict) and isinstance(data.get("payload"),dict) and data["payload"].get("schema")==SCHEMA


def pinned_service(official,bundle,root,record,read_input,toolbox):
    if (not isinstance(record,dict) or record.get("tool")!="referral_market" or record.get("directory")!="referral_market"
            or type(record.get("version")) is not int or record["version"]<1 or set(record.get("files",{}))!=FILES):
        raise ValueError("invalid referral binding")
    folder=bundle/"referral_market"
    def verify():
        blobs={name:read_input(folder/name) for name in FILES}
        hashes={name:sha256(raw).hexdigest() for name,raw in blobs.items()}
        receipt=json.loads(blobs["forge.json"])
        if hashes!=record["files"] or receipt.get("version")!=record["version"] or receipt.get("tool")!="referral_market":
            raise ValueError("referral provenance mismatch")
        if receipt.get("sha256")!={name:hashes[name] for name in FILES-{"forge.json"}}:
            raise ValueError("referral forge mismatch")
        permission=official.forge_runner.parse_permission(blobs["permission.yml"].decode())
        if permission.get("permission")!=PERMISSION or permission.get("version")!=record["version"]:
            raise ValueError("referral capability mismatch")
    verify()
    def invoke(data):
        verify();box=toolbox()
        if Path(box.root)!=root:raise ValueError("referral toolbox root mismatch")
        out=official.Toolbox.run(box,"referral_market","call",data,d=folder)
        if not out.get("ok") or not isinstance(out.get("result"),dict):
            return {"reply":"소개 서비스를 일시적으로 사용할 수 없습니다.","state":"completed",
                    "data":{"schema":SCHEMA,"status":"service_unavailable"}}
        return out["result"]
    return invoke


def route_service(original,invoke,audit_path=None):
    def public_answer(self,args):
        if service_request(args.get("data")):
            began=time.time()
            result=invoke(args["data"])
            if audit_path is not None:
                try:
                    from dialogue_privacy import text as private_text,data as private_data
                    payload=args['data']['payload'];answer=result.get('data',{})
                    reference=payload.get('referral_id') or answer.get('referral_id')
                    record={'schema':'r4.referral.audit.v1','id':secrets.token_hex(16),
                            'task_key':sha256(str(args.get('task_id','')).encode()).hexdigest(),
                            'at':began,'finished_at':time.time(),'action':payload.get('action'),
                            'actor_key':sha256(str(payload.get('actor','')).lower().encode()).hexdigest(),
                            'referral_key':sha256(str(reference).encode()).hexdigest() if reference else None,
                            'request_text':private_text(args.get('text','')),'request_data':private_data(args['data']),
                            'response_text':private_text(result.get('reply','')),'response_data':private_data(answer),
                            'status':answer.get('status'),'source':'live_host'}
                    path=Path(audit_path);path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    fd=os.open(path,os.O_CREAT|os.O_WRONLY|os.O_APPEND|os.O_NOFOLLOW,0o600)
                    with os.fdopen(fd,'w') as output:
                        info=os.fstat(output.fileno())
                        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:raise ValueError('unprotected referral audit')
                        output.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n')
                except (OSError,ValueError,TypeError,KeyError,ImportError):
                    self.referral_audit_failed=True
            return {"ok":True,"result":result}
        return original(self,args)
    return public_answer


class ReferralCandidates:
    def __init__(self,path):self.path=Path(path)
    def read(self,now):
        try:
            info=self.path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or self.path.resolve()!=self.path:
                return []
            with sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=.2) as db:
                rows=db.execute("SELECT o.body FROM offer o JOIN partner p ON o.partner=p.wallet WHERE o.until>? AND p.until>? ORDER BY o.id LIMIT 12",(now,now)).fetchall()
            values=[json.loads(r[0]) for r in rows]
            fields={"id","partner","shop","url","sku","unit","grade","price_credits","until","fee_bps","fee_cap","stock_status","name","category"}
            return [v for v in values if isinstance(v,dict) and set(v)==fields and v["until"]>now]
        except (OSError,ValueError,sqlite3.Error,TypeError):return []


def extract_selection(raw):
    from decision_wire import unique
    value=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(value,dict) or "ref" not in value:return raw,None
    selected=value.pop("ref")
    return json.dumps(value,ensure_ascii=False),selected


def attach_selection(result,decision,selected,prepared,provider,now):
    """Display a model selection only; no introduction, sharing, invoice or reservation."""
    if selected is None:return False
    if (not isinstance(result,dict) or result.get("data",{}).get("payment_request")!={"status":"not_issued"}
            or decision.get("action")!="hold" or decision.get("item") is not None):return False
    if not isinstance(selected,list) or len(selected)!=2 or type(selected[0]) is not int or not 0<=selected[0]<len(prepared):return False
    relation=selected[1]
    if relation not in {"match","alternative"} or relation=="alternative" and decision.get("allow_alternatives") is not True:return False
    item=prepared[selected[0]]
    if provider is None or not any(fresh==item for fresh in provider.read(now)):return False
    data=result["data"]
    data["partner_recommendation"]={"offer":item,"relation":relation,"binding":False,
                                    "sharing_consent_required":True,"introduction_created":False,
                                    "next_service_action":"introduce","service_schema":SCHEMA}
    result["reply"]+=(f"\n협력샵 참고 견적: {item['shop']}의 {item['name']} ({item['sku']}, {item['grade']}등급), "
                       f"상품가 {item['price_credits']:,} 크레딧. 상대 샵이 제공한 견적이며 재고·조건은 결제 전 다시 확인해야 합니다. "
                       f"A2A 문의 주소: {item['url']}. 본점 결제권이나 재고 예약이 아닙니다. "
                       "소개 서비스로 연결하려면 지갑 정보 공유에 서명 동의가 필요합니다. 상품 대금은 판매샵에 직접 지불하며 소개비는 협력샵이 부담합니다.")
    return True
