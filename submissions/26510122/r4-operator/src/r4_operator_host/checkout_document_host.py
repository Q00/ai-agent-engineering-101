"""Read-only existing contracts. Model selects; no signing, reservation or ledger writes."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from decision_wire import unique

CODE = re.compile(r"[A-Za-z0-9_-]{43}\Z")
GRADE_POLICY = ("시장 인증서 cert.cert.grade는 입고 당시 인증 등급이고, 결제권 claim은 해당 거래에서 안내한 등급입니다. "
    "입고 인증 A와 거래 등급 C는 서로 다른 시점의 기록일 수 있습니다. 입고 인증서를 C로 고치거나 재서명하지 않습니다. "
    "기존 결제권의 claim이 C이고 거래 조건이 맞으면 그 결제권을 그대로 사용하며 중복 결제하지 마세요. "
    "개별 결제권을 확인하거나 다시 받으려면 비공개 A2A에 기존 권리코드를 보내 주세요. 고객명만으로는 결제권을 연결하지 않습니다.")

def contract(sale):
    token = sale["jwt"]
    if not isinstance(token, str) or len(token)>65536: raise ValueError("invalid stored contract")
    parts = token.split(".")
    if len(parts)!=3: raise ValueError("invalid stored contract")
    data=json.loads(base64.urlsafe_b64decode(parts[1]+"="*(-len(parts[1])%4)))
    if (data.get("claim")!=sale["grade"] or data.get("item")!=sale["sku"]
            or data.get("price")!=sale["price"] or data.get("unit")!=sale["unit"]
            or data.get("id")!=sale["id"] or data.get("shop")!="outseop-r4"):
        raise ValueError("stored contract differs from ledger")
    cert=data.get("cert",{}).get("cert",{})
    if (cert.get("grade") not in ("A","B","C") and not (cert.get("kind")=="food" and cert.get("grade") is None)) or cert.get("sku")!=sale["sku"]:
        raise ValueError("invalid stored certificate")
    return cert["grade"]

def grade_note(token, sku, grade, price, unit):
    parts=token.split(".")
    if len(parts)!=3:return ""
    data=json.loads(base64.urlsafe_b64decode(parts[1]+"="*(-len(parts[1])%4)))
    if (data.get("claim"),data.get("item"),data.get("price"),data.get("unit"))!=(grade,sku,price,unit):
        raise ValueError("rendered contract differs from native facts")
    cert=data.get("cert",{}).get("cert",{})
    if cert.get("grade") not in ("A","B","C") or cert.get("sku")!=sku:return ""
    return (f"결제권 거래등급 claim={grade}, 입고 당시 시장 인증등급 cert.cert.grade={cert['grade']}입니다. "
            "입고 당시 인증과 거래 시 안내 등급을 구분한 것으로, 이 결제권의 거래등급은 "
            f"{grade}입니다. 입고 인증서를 변경하거나 새 결제권을 발급할 필요가 없습니다.")

class ExistingDocuments:
    def __init__(self,path): self.path=Path(path)
    def read(self,right):
        if not isinstance(right,str) or not CODE.fullmatch(right):return []
        info=self.path.lstat()
        if (self.path.resolve(strict=True)!=self.path or not stat.S_ISREG(info.st_mode)
                or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600):
            raise ValueError("unprotected contract ledger")
        owner=sha256(right.encode("ascii")).hexdigest()
        with sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=1) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            rows=[dict(r) for r in db.execute("SELECT * FROM sale WHERE owner=? ORDER BY created DESC LIMIT 16",(owner,))]
        for row in rows:row["certificate_grade"]=contract(row)
        return rows
    @staticmethod
    def facts(rows):
        return [{"sku":r["sku"],"contract_grade":r["grade"],"supply_certificate_grade":r["certificate_grade"],
                 "price_credits":r["price"],"status":r["status"]} for r in rows]
    def answer(self,choice,right,records):
        index=choice.get("index")
        if set(choice)!={"action","index"} or type(index) is not int or not 0<=index<len(records):
            raise ValueError("unbound existing document")
        old=records[index]
        current=next((r for r in self.read(right) if r["id"]==old["id"]),None)
        if current is None or current["jwt"]!=old["jwt"]:raise ValueError("existing document changed")
        fact=self.facts([current])[0]
        certificate_label=current["certificate_grade"] or "미기재(식품 인증)"
        reply=(f"{current['sku']} 기존 결제권의 거래등급은 {current['grade']}, "
               f"입고 당시 인증등급은 {certificate_label}입니다. ")
        data={"existing_document":fact,"payment_request":{"status":"not_issued"}}
        if current["status"]!="issued":
            reply+=f"장부 상태는 {current['status']}입니다. 결제권을 재발급하거나 추가 송금을 요청하지 않았습니다."
            return {"reply":reply,"state":"input_required","data":data}
        if choice["action"]=="replay":
            data.update(checkout_jwt=current["jwt"],sku=current["sku"],grade=current["grade"],
                        price=current["price"],unit=current["unit"],warranty_hours=48,original_contract_reused=True)
            # This marker means the SAME stored document, never a fresh issuance.
            data["payment_request"]={"status":"existing_document_replayed"}
            reply+=(f"기존 결제권을 변경 없이 다시 전달합니다. 상품가 {current['price']:,} 크레딧, "
                    f"가게 송금 {current['expected_wei']} wei, 시장 수수료 {current['fee_wei']} wei, 실제 가스 별도입니다. "
                    "이미 송금했다면 다시 송금하지 말고 원송금 해시와 기존 권리코드로 결제확인을 요청해 주세요.")
        else:reply+="기존 서명을 변경하지 않았습니다. "+GRADE_POLICY
        return {"reply":reply,"state":"input_required","data":data}

def document_choice(raw,documents,right,records):
    value=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(value,dict) or "document" not in value:return None
    if set(value)!={"document"} or not isinstance(value["document"],dict):raise ValueError("invalid document choice")
    choice=value["document"]
    if choice=={"action":"explain_grades"}:
        return {"reply":GRADE_POLICY,"state":"input_required","data":{"payment_request":{"status":"not_issued"}}}
    if choice.get("action") not in ("explain","replay","status") or documents is None:
        raise ValueError("invalid document action")
    return documents.answer(choice,right,records)
