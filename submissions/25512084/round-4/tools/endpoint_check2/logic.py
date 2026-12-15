import json, httpx

def run(args, kit):
    host = args.get('host') or 'enhancing-guy-assembled-judy.trycloudflare.com'
    base = 'https://' + host
    text = args.get('text') or '안녕하세요, 재고 문의드립니다. 계란 20구 있나요?'
    out = {'base': base}
    try:
        r = httpx.get(base + '/.well-known/agent-card.json', timeout=15)
        out['card_status'] = r.status_code
        try:
            j = r.json()
            out['card_name'] = j.get('name')
            out['card_desc_len'] = len(j.get('description') or '')
        except Exception:
            out['card_body'] = r.text[:200]
    except Exception as e:
        out['card_error'] = type(e).__name__ + ': ' + str(e)[:120]
    payload = {"jsonrpc":"2.0","id":"probe1","method":"message/send","params":{"message":{"messageId":"probe-1","role":"user","parts":[{"kind":"text","text":text}],"metadata":{"from":"selfprobe"}}}}
    try:
        r = httpx.post(base + '/', json=payload, timeout=25)
        out['rpc_status'] = r.status_code
        try:
            j = r.json()
            out['reply_raw'] = json.dumps(j, ensure_ascii=False)[:600]
        except Exception:
            out['reply_raw'] = r.text[:300]
    except Exception as e:
        out['rpc_error'] = type(e).__name__ + ': ' + str(e)[:120]
    return out
