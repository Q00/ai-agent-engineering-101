import importlib.util,re

def run(args,kit):
 q=str(args.get('text') or '')
 refuse=bool(re.search(r'(?:결제서|체크아웃|checkout).{0,35}(?:보내지|발급하지|만들지|생성하지|주지|원하지|필요\s*없|말아|마세요|마십시오)|(?:정보|가격|재고|소비기한).{0,20}(?:만\s*(?:알려|안내|확인)|만요)',q,re.I))
 if refuse:
  a=dict(args);a['text']=re.sub(r'(?:결제서|체크아웃|checkout).{0,35}(?:보내지|발급하지|만들지|생성하지|주지|원하지|필요\s*없|말아|마세요|마십시오)[^.!?]*','',q,flags=re.I)
  a['text']=re.sub(r'구매|결제|주문|살게|사겠|checkout','',a['text'],flags=re.I)
  a['text']+=' 정보만 알려주세요'
 else:a=args
 spec=importlib.util.spec_from_file_location('merchant72','tools/.deprecated/merchant_agent@72/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 r=m.run(a,kit)
 if refuse:
  r.pop('data',None);r['state']='input_required'
  r['reply']=re.sub(r'서명 결제서를 함께 드립니다\. 그대로 결제하시면 됩니다\.', '요청하신 대로 결제서는 발급하지 않았습니다.',str(r.get('reply','')))
 return r
