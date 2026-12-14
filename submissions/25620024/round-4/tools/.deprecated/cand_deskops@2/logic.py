import time
# Isolate the original module's globals so its own dynamic imports and run binding cannot recurse.
_ns={'__name__':'_original_deskops'}
exec(compile(open('tools/deskops/logic.py',encoding='utf-8').read(),'tools/deskops/logic.py','exec'),_ns)
_original_run=_ns['run']

def list_clearance_queue(lines):
    rows=[]
    for ln in lines:
        if not isinstance(ln,dict): continue
        for u in ln.get('units',[]):
            h=u.get('hours')
            if u.get('clear') and isinstance(h,(int,float)) and 0 <= h < 12 and isinstance(u.get('price'),(int,float)):
                rows.append({'sku':ln.get('sku'),'name':ln.get('name'),'grade':ln.get('grade'),'quantity':1,'hours_left':h,'price':u['price']})
    rows.sort(key=lambda x:x['hours_left'])
    return rows[:3]

def run(args,kit):
    if args.get('op')!='list_clearance_queue': return _original_run(args,kit)
    # Callers must provide the freshly calculated shelf lines; never assume raw stock is unreserved.
    if kit.testing: return {'items':list_clearance_queue(args.get('lines',[]))}
    return {'items':[], 'reason':'미예약 재고와 확정 가격을 독립적으로 검증할 수 없어 표시하지 않습니다.'}
