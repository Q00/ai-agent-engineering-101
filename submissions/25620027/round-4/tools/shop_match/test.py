from logic import stock_names,stock_name_fits,detail,matches,parse

def test(run,kit):
    a={'sku':'G159be1f8','name':'[반찬천국] 취나물','kind':'food','category':'식품>반찬/젓갈'}
    b={'sku':'Gdd41552f','name':'무농약 콩나물 1kg','kind':'food','category':'식품>신선야채'}
    c={'sku':'G5c96ee78','name':'실큰두부 300g','kind':'food','category':'식품>두부'}
    d={'sku':'G02f9f99c','name':'한상궁 총각김치 2kg','kind':'food','category':'식품>김치'}
    rows=[a,b,c,d]
    for text,expected in [('취나물이나 제철 신선한 채소',a),('콩나물이나 냉장 반찬',b),
                          ('두부나 신선한 채소',c),('총각김치나 나물 반찬',d)]:
        assert stock_names(text,rows)=={expected['sku']}
    assert stock_names('취나물은 말고 콩나물 주세요',rows)=={b['sku']}
    assert stock_names('제철 신선한 채소나 반찬',rows)==set()
    item=detail({'items':[{'label':'채소','leaf':'신선야채'}]},'취나물이나 신선한 채소')['items'][0]
    assert matches(a,item) and not matches(b,item)
    assert stock_names('두부랑 취나물 주세요',rows)=={a['sku'],c['sku']}
    assert stock_names('취나물은 됐고 콩나물 주세요',rows)=={b['sku']}
    assert stock_names('두부만 주세요',rows)=={c['sku']}
    options=detail({'items':[{'label':'채소','leaf':'신선야채'}]},'콩나물이랑 취나물')['items'][0]
    assert matches(a,options) and matches(b,options)
    # c134-today: '오늘' asking whether stock exists is not an expiry condition; a time of use keeps it
    now=1796660797
    hours=lambda text:parse({'text':text},{},{},now).get('need_hours')
    assert hours('조림용 생선이나 고기가 오늘 있습니까?') is None
    assert hours('오늘 실제 재고 있나요? 등급과 남은 기한 알려주세요.') is None
    # only stock questions are released: everything else keeps the live deadline (12/08 review)
    for text in ('조건이 안 맞으면 오늘은 안 살게요.', '오늘 먹을 두부 주세요.', '오늘 안에 쓸 계란', '오늘 써야 해서 계란 주세요.',
                 '고등어 오늘까지 괜찮은 걸로 주세요.', '오늘 고등어 있어요? 기한 짧은 건 안 돼요.', '오늘 점심 메뉴로 고등어 주세요.'):
        assert hours(text) is not None, text
    assert hours('내일 먹을 두부') is not None
    # c134 v3 (E6): a period anywhere in the turn keeps the live deadline
    for text in ('오늘은 고등어 있나요? 다음 주까지 먹으려고요.', '오늘 두부 있어요? 이틀 안에 먹을 거예요.',
                 '오늘 고등어 있으면 살게요. 금요일에 먹을 거예요.', '오늘 고등어 있어요? 오래 두고 먹을 거예요.'):
        assert hours(text) is not None, text
