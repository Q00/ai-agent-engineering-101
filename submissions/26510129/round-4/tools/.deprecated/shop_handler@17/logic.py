from pathlib import Path
def run(args,kit):
 raise RuntimeError('handler not loaded')
_src=Path('handler_v16_logic.py').read_text(encoding='utf8')
_old="   lines.append(w+': 지금 없습니다.');unmet.append(w)"
_new="   if any(w in plan[sku].get('words',[]) if sku in plan else any(u.get('sku')==sku and w in u.get('name','') for u in units) for _,sku in selected):continue\n"+_old
assert _src.count(_old)==1
exec(compile(_src.replace(_old,_new), 'shop_handler_v17', 'exec'),globals())
