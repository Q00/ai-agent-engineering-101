"""One display/audit redaction policy; never return credentials or payment rights."""
import math
import re

HIDDEN={"signature","sig","sig_buyer","sig_seller","checkout_jwt","jwt","token","api_key","private_key",
        "secret","password","authorization","cookie","nonce","right","right_code","wait_voucher","recovery_code"}


def text(value, limit=12000):
    value=str(value or "")[:131072]
    value=re.sub(r"(?i)Bearer\s+\S+", "Bearer [비공개]",value)
    value=re.sub(r"\b(?:sk-|ghp_|github_pat_)[A-Za-z0-9_-]+", "[비공개]",value)
    value=re.sub(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[서명 문서 비공개]",value)
    value=re.sub(r"0x[0-9a-fA-F]{32,}", "[지갑·거래 해시 비공개]",value)
    value=re.sub(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])", "[권리·식별 코드 비공개]",value)
    value=re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[이메일 비공개]",value)
    value=re.sub(r"(?<!\d)01[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)", "[연락처 비공개]",value)
    return value[:limit]+("\n[긴 메시지 일부 생략]" if len(value)>limit else "")


def data(value, depth=0):
    if depth>8:return "[깊은 자료 생략]"
    if isinstance(value,dict):
        return {str(k)[:100]:("[비공개]" if str(k).casefold() in HIDDEN else data(v,depth+1)) for k,v in list(value.items())[:60]}
    if isinstance(value,list):return [data(v,depth+1) for v in value[:60]]
    if isinstance(value,str):return text(value,4000)
    if value is None or isinstance(value,(bool,int)):return value
    if isinstance(value,float):return value if math.isfinite(value) else None
    return text(value,4000)
