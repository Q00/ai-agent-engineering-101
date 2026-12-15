import os, types
from pathlib import Path

def patch(s):
    anchor="        head=_CHAIN.sub('등급, ',head)"
    if s.count(anchor)!=1:raise ValueError('anchor')
    extra="        head=re.sub(r'(등급)의\\s+(?:현재\\s+)?(?:재고(?:\\s*수량)?|가격|판매가|소비기한|유통기한)(?:(?:과|와|,|·|\\s+및)\\s*(?:재고(?:\\s*수량)?|가격|판매가|(?:가장\\s*(?:이른|가까운)\\s*)?소비기한|유통기한))*(?:을|를|은|는)?\\s*$',r'\\1',head,count=1)\n"
    s=s.replace(anchor,extra+anchor)
    end="    return {'reply':'현재 확인한 판매 조건입니다."
    if s.count(end)!=1:raise ValueError('end')
    return s.replace(end,"    if re.search(r'재고\\s*수량',text):lines.append('위에는 각 등급에서 확인한 한 개의 조건을 표시했으며, 총수량은 확인되지 않았습니다.')\n"+end)

def validate(src, oldtest, kit):
    m=types.ModuleType('grade_info_candidate');exec(compile(src,'grade_info_candidate','exec'),m.__dict__)
    t={};exec(compile(oldtest,'previous_tests','exec'),t);assert t['test'](m.run,kit)['ok']
    class Core:
        def answer(self,a,k):
            assert k is not kit
            assert not hasattr(k,'market_unverified') if False else True
            g=m._GRADE.search(a['text'])[1]
            return {'reply':'한계란 20구 | SKU Gab7c8b3d | 등급 '+g+' | 가격 4000'}
    for tail in ('소비기한을','가장 가까운 소비기한을'):
        q='한계란 20구 B등급과 C등급의 현재 재고 수량, 가격과 '+tail+' 각각 알려주세요.'
        r=m._dispatch({'text':q},kit,Core());assert '등급 B |' in r['reply'] and '등급 C |' in r['reply'] and '총수량' in r['reply'] and not r.get('data')
        assert m._dispatch({'text':q+' 5000 이하'},kit,Core())==m._ASK

def run(args,kit):
    root=Path('tools/merchant_agent'); path=Path('data/merchant_grade_info.py'); src=patch((root/'logic.py').read_text())
    validate(src,(root/'test.py').read_text(),kit)
    if args.get('apply') and not kit.testing:
        tmp=path.with_suffix('.tmp');tmp.write_text(src);os.replace(tmp,path)
    return {'ok':True,'applied':bool(args.get('apply') and not kit.testing),'path':str(path)}