from logic import named_stockout

def test(run,kit):
    import json,re,tempfile
    from pathlib import Path
    facts={'GROUP_ACK':re.compile('말고|제외'),'explicit_products':lambda text:[]}
    ciabatta='듬뿍 든든한 한끼 식사대용 치아바타 6종 2개 골라담기'
    spinach='국내산 시금치 1kg'
    items={
      'Gfd644e44':{'name':ciabatta,'kind':'food','category':'식품>빵/제과>빵'},
      'G35745411':{'name':spinach,'kind':'food','category':'식품>야채/과일>신선야채(부패주의)'},
      'G00000001':{'name':'호밀빵','kind':'food','category':'식품>빵/제과>빵'},
      'G00000002':{'name':'쌈채소','kind':'food','category':'식품>야채/과일>신선야채(부패주의)'},
    }
    live=[dict(items[s],sku=s,unit=s,status='stock',grade='B',expires_at=7200) for s in ('G00000001','G00000002')]
    live.append({'sku':'G00000003','name':'휴대폰 케이스','kind':'goods','category':'기타','grade':'A'})
    base={'reply':'어떤 품목을 찾으시는지 한 번 더 말씀해 주세요','state':'input_required'}
    with tempfile.TemporaryDirectory(dir='state' if Path('state').is_dir() else None) as folder:
        root=Path(folder)
        (root/'catalog_index.json').write_text(json.dumps({'items':items}))
        incoming=['안녕하세요. '+ciabatta+' 오늘 재고 있나요? 실제 가격, 등급과 소비기한 확인 부탁드려요. 조건 확인하고 결정할게요.',
            spinach+' 찾습니다. 지금 실제 재고 있습니까? 등급, 남은 소비기한, 최종 가격 확인해 주시고, 조건 괜찮으면 그 상품의 서명된 결제서 주이소.']
        expected=['치아바타 6종','국내산 시금치 1kg']
        alternatives=['호밀빵','쌈채소']
        for text,label,alt in zip(incoming,expected,alternatives):
            result=named_stockout(base,text,root,1,lambda p:{'units':live},facts)
            assert result['reply'].startswith(label) and '지금 없습니다' in result['reply']
            assert alt in result['reply'] and '케이스' not in result['reply'] and result['reply'].count('\n')==1
        present=[{**items['Gfd644e44'],'sku':'Gfd644e44','grade':'A','expires_at':7200}]
        assert named_stockout(base,incoming[0],root,1,lambda p:{'units':present},facts)==base
        assert named_stockout(base,'추천 있나요?',root,1,lambda p:{'units':live},facts)==base
        absent=named_stockout(base,incoming[0],root,1,lambda p:{'units':[]},facts)
        assert '지금 없습니다' in absent['reply'] and '대신' not in absent['reply']
