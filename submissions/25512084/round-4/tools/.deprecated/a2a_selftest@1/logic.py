import httpx,json

def run(args,kit):
    a=args or {};base=(a.get('url') or kit.shop_url).rstrip('/');text=a.get('text') or '안녕하세요, 재고 확인 부탁드립니다'
    out={}
    try:
        r=httpx.get(base+'/.well-known/agent-card.json',timeout=20);out['card_status']=r.status_code
        try:out['card_name']=r.json().get('name')
        except Exception:out['card_head']=r.text[:120]
    except Exception as e:out['card_error']=str(e)[:160]
    payload={'jsonrpc':'2.0','id':1,'method':'message/send','params':{'message':{'role':'user','parts':[{'kind':'text','text':text}],'messageId':'self-'+str(int(__import__('time').time()))}}}
    try:
        r=httpx.post(base+'/a2a',json=payload,timeout=45);out['rpc_status']=r.status_code
        try:
            j=r.json();res=j.get('result') or {}
            parts=(res.get('parts') or [])
            out['reply']=parts[0].get('text') if parts and isinstance(parts[0],dict) else str(res)[:400]
            out['state']=res.get('status',{}).get('state') if isinstance(res.get('status'),dict) else None
        except Exception:out['rpc_head']=r.text[:300]
    except Exception as e:out['rpc_error']=str(e)[:160]
    return out
