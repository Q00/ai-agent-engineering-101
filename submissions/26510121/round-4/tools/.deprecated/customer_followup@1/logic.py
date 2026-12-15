import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))

def run(args, kit):
    kind=str(args.get('kind') or '')
    request=args.get('request')
    if not isinstance(request,dict):
        return {'state':'rejected','reason':'request_required'}
    evidence=args.get('verified_order_evidence')
    stock=args.get('verified_out_of_stock')
    if kind in ('return','refund'):
        if not isinstance(evidence,dict) or evidence.get('verified') is not True:
            return {'state':'rejected','reason':'verified_order_evidence_required'}
        fn='local_return'; payload=dict(request); payload['claim']=False
    elif kind in ('purchase_request','purchase'):
        if not isinstance(stock,dict) or stock.get('verified') is not True:
            return {'state':'rejected','reason':'verified_out_of_stock_required'}
        fn='local_purchase_request'; payload=request
    elif kind in ('requested_stock','stock'):
        if not isinstance(stock,dict) or stock.get('verified') is not True:
            return {'state':'rejected','reason':'verified_out_of_stock_required'}
        fn='local_requested_stock'; payload=request
    else:
        return {'state':'rejected','reason':'unsupported_kind'}
    try:
        import shop.negotiation_bridge as nb
        f=getattr(nb,fn)
        out=f(payload)
        return {'state':'completed','kind':kind,'result':out}
    except Exception as e:
        return {'state':'rejected','reason':'bridge_error','error':type(e).__name__}
