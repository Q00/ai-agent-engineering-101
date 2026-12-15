"""The A2A sale handler behind the forged availability_a2a tool (v11 is a two-line stub that calls run here).

Same contract as availability_a2a v10 (authenticated inventory and chain rules read in parallel, the sale path in
negotiation_bridge.local_stock_a2a, checkouts signed with the shop's key), plus the market's model desk passed as
`complete`, so the sale path can log the model's reading of each message (shop/understanding.py). Keeping the logic
here, as wholesale_ops does with shop/wholesale.py, lets it change without forging the tool again.
"""
from concurrent.futures import ThreadPoolExecutor
import inspect
import time

MODEL_TIMEOUT = 8


def model_desk(kit, httpx):
    """complete(prompt) -> text through the market's model desk with the shop's market token."""
    def complete(prompt):
        body = {"model": "market", "max_tokens": 600, "messages": [{"role": "user", "content": prompt}]}
        headers = {"authorization": "Bearer " + kit.token("shop"), "content-type": "application/json"}
        with httpx.Client(timeout=MODEL_TIMEOUT) as client:
            response = client.post(kit.market.rstrip("/") + "/llm/v1/chat/completions", json=body, headers=headers)
            response.raise_for_status()
            return response.json()["choices"][0]["message"].get("content") or ""
    return complete


def run(args, kit):
    import httpx
    from .negotiation_bridge import local_stock_a2a
    try:
        inspect.signature(local_stock_a2a).bind({}, lambda claims: None)
    except (TypeError, ValueError):
        return {"defer": True}
    headers = {"Authorization": "Bearer " + kit.token("shop"), "Accept": "application/json"}
    with httpx.Client(base_url=kit.market, headers=headers, timeout=15) as client:
        with ThreadPoolExecutor(max_workers=2) as reads:
            chain_response = reads.submit(client.get, "/api/chain")
            inventory_response = reads.submit(client.get, "/api/inventory")
            chain_reply, inventory_reply = chain_response.result(), inventory_response.result()
        chain_reply.raise_for_status()
        inventory_reply.raise_for_status()
        chain, inventory = chain_reply.json(), inventory_reply.json()
    now = int(time.time())
    observed_at = int((inventory.get("observed_at") if isinstance(inventory, dict) else None)
                      or (chain.get("observed_at") if isinstance(chain, dict) else None) or now)
    complete = None if getattr(kit, "testing", False) else model_desk(kit, httpx)
    return local_stock_a2a({"args": args, "inventory": inventory, "chain": chain, "observed_at": observed_at,
                            "now": now, "shop": kit.name, "shop_url": kit.shop_url},
                           lambda claims: kit.sign_jwt(claims, role="shop"), complete=complete)
