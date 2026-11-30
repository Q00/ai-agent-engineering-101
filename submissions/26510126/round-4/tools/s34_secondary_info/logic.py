from pathlib import Path

def run(args,kit):
 p=Path('test_s34_secondary_fixture.txt' if kit.testing else 'test_handler_choice_logic.py')
 old="return {'reply':info(u)+' 결제서를 보내드립니다. 보관·포장 상태는 확인하지 않았습니다.'"
 new="more=re.findall(r'([가-힣]{2,})\\s*재고도',text); extra='';\n     for term in more:\n      found=[x for x in inv.get('units',[]) if term in x.get('name','') and price(x) is not None]; extra+=' '+(info(found[0]) if found else term+' 재고는 확인되지 않았습니다.')\n     return {'reply':info(u)+' 결제서를 보내드립니다.'+extra+' 보관·포장 상태는 확인하지 않았습니다.'"
 if kit.testing:p.write_text(old)
 s=p.read_text(); assert s.count(old)==1; s=s.replace(old,new); compile(s,'candidate','exec') if not kit.testing else None; p.write_text(s); return {'length':len(s)}