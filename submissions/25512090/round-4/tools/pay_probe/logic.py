import json

def run(args, kit):
    address = str(args["address"])
    wei = int(args.get("wei", 0))
    try:
        h = kit.pay(address, wei, "0x", role="shop")
        return {"ok": True, "tx_hash": h}
    except Exception as e:
        return {"ok": False, "error": str(e)}
