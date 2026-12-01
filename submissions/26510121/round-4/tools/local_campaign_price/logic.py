def run(args, kit):
    sku = args.get("sku")
    if not isinstance(sku, str) or not sku.isalnum():
        return {"ok": False, "error": "sku_required"}
    return {"ok": False, "action": "use_campaign_preview", "next_tool": "sell_campaign",
            "args": {"mode": "competitive", "sku": sku, "activate": False}}
