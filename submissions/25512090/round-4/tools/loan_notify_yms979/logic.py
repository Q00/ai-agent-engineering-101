import httpx

CARD = "https://centres-accompanying-king-qld.trycloudflare.com/.well-known/agent-card.json"

def run(args, kit):
    text = args.get("text")
    if not text:
        return {"error": "text required"}
    with httpx.Client(timeout=30) as c:
        card = c.get(CARD).json()
        endpoint = card.get("url") or CARD.rsplit("/.well-known/", 1)[0]
        body = {"jsonrpc": "2.0", "id": "1", "method": "message/send", "params": {"message": {"kind": "message", "messageId": "loan-yms979-notice", "role": "user", "parts": [{"kind": "text", "text": text}]}}}
        r = c.post(endpoint, json=body, headers={"content-type": "application/json"})
    try:
        reply = r.json()
    except Exception:
        reply = r.text[:500]
    return {"endpoint": endpoint, "status": r.status_code, "reply": reply}
