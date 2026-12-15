def test(run,kit):
 g=run.__globals__;t=g['SALE_FROM']+60;B='A등급만 들이는 Kiro Select | '
 u=dict(sku='G0667d440',unit='u1',name='매트리스',grade='A',kind='goods',list_price=349000,cost=248000,supplied_at=t-3600,expires_at=None)
 f=dict(u,sku='G4e4eabdb',unit='u2')
 g.update(_sale_b=lambda u,p,t:(250000,300000),_sale_fp=lambda u,p,t:300000)
 assert g['sale_bounds'](u,{},t)==(175000,210000) and g['sale_bounds'](f,{},t)==(200000,240000)
 assert g['sale_fp'](u,{},t)==210000 and g['sale_fp'](f,{},t)==240000
 assert g['sale_bounds'](u,{},t-120)==(250000,300000) and g['sale_fp'](u,{},t-120)==300000
 g['_sale_b']=lambda u,p,t:None;assert g['sale_bounds'](u,{},t) is None
 d={'units':[u]};x=dict(ok=True,text=B+'매트리스 210,000원 · 현재 A등급 · 72시간 보증, 배송·설치비 없음',sku=u['sku'],unit='u1',interval_seconds=300)
 y=g['sale_text'](x,d,{},[],t);assert y['text']==g['SUMMARY'] and y['unit']=='u1' and len(g['SUMMARY'])<=160
 rows=[dict(text=g['SUMMARY'],at=t-60)];y=g['sale_text'](x,d,{},rows,t)
 assert y['text']==B+'마감 세일 30% · 매트리스 210,000원 · 현재 A등급 · 72시간 보증, 배송·설치비 없음'
 rows.append(dict(text=y['text'],at=t-30));assert g['sale_text'](x,d,{},rows,t)['text'].startswith(B+'마감 할인 30% · ')
 assert g['sale_text'](x,d,{},[],t-120)==x
 c=dict(u,sku='Gcc',unit='u3',grade='C',list_price=534000);g.update(DEEP=(5,10),first_price=lambda u,p,t:37380)
 x=dict(ok=True,text=B+'정리 특가 소형 냉장고 53,400원(정가 534,000원) · 현재 C등급(보관 중 하락) · 72시간 안 고장 나면 전액 환불',sku='Gcc',unit='u3')
 y=g['sale_text'](x,{'units':[c]},{},rows,t)
 assert y['text']==B+'마감 세일 30% · 정리 특가 소형 냉장고 37,380원(정가 534,000원) · 현재 C등급(보관 중 하락) · 72시간 안 고장 나면 전액 환불, 배송·설치비 없음',y['text']
 return run({},kit)['ok'] is False
