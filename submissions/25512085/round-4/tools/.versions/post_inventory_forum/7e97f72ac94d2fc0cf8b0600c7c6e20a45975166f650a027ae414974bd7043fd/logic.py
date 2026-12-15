import httpx

def run(args, kit):
    text = args.get("text")
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "error": "text_required"}
    payload = {"text": text}
    if args.get("thread") is not None:
        payload["thread"] = args["thread"]
    response = httpx.post(
        kit.market + "/api/forum",
        headers={"Authorization": "Bearer " + kit.token("shop")},
        json=payload,
        timeout=20,
    )
    if response.status_code == 429:
        body = response.json() if response.content else {}
        wait = body.get("wait", body.get("retry_after", response.headers.get("Retry-After")))
        return {"ok": False, "rate_limited": True, "wait": wait}
    try:
        body = response.json()
    except ValueError:
        body = {"status_code": response.status_code, "text": response.text}
    return {"ok": response.is_success, "result": body}
