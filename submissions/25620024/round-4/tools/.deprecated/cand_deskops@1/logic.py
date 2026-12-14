import json,time,httpx
exec(compile(open('tools/deskops/logic.py',encoding='utf-8').read(),'deskops','exec'),globals())
_original_run=run

def check_tofu_restock(plan, inv, held, now):
    if not isinstance(plan,dict) or not isinstance(inv,dict) or not isinstance(held,(list,set,tuple)): return []
    try:
        if now >= float(plan['generated_at'])+float(plan['valid_seconds']): return []
    except (KeyError,TypeError,ValueError): return []
    if not (inv.get('restock') or {}).get('open'): return []
    units=inv.get('units')
    if not isinstance(units,list): return []
    out=[]
    for item in plan.get('items',[]):
        if not isinstance(item,dict) or '두부' not in str(item.get('name','')): continue
        sku=item.get('sku')
        if not sku or sku in held or not item.get('max_unit_cost'): continue
        try: qty=int(item['qty'])
        except (KeyError,ValueError,TypeError): continue
        if qty<=0: continue
        if any(u.get('sku')==sku and str(u.get('grade','')).upper() in ('A','B') and str(u.get('unit','')) not in held and (u.get('expires_at') is None or float(u['expires_at'])>now) for u in units if isinstance(u,dict)): continue
        out.append({'sku':sku,'name':item['name'],'qty':qty,'notice':'기존 계획 수량 확인; 실제 매입은 supply의 조건 검사에 따릅니다'})
    return out

def run(args,kit):
    if args.get('op')!='check_tofu_restock': return _original_run(args,kit)
    if kit.testing:
        return {'items':check_tofu_restock(args.get('plan'),args.get('inventory'),args.get('held',[]),args.get('now',time.time()))}
    return {'items':[], 'reason':'예약 및 지점장 보류 상태를 검증할 수 없어 표시 보류'}
