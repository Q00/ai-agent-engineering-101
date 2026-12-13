from logic import scan,hourly

def test(run,kit):
 def row(t,f,s,r):return {'ts':t,'from':f,'text':s,'reply':r}
 t=[row(8000,'A','냉장고 있나요','예산은 얼마인가요?'),row(8400,'A','삼성 298L로 하겠습니다. 서명 checkout 보내 주세요','예산은 얼마인가요?'),row(8500,'A','삼성 298L로 하겠습니다','예산은 얼마인가요?'),row(8650,'B','G4e4eabdb 사겠습니다','현재 재고가 없습니다.'),row(8750,'C','서명 오류가 나요','확인하겠습니다'),row(8800,'D','살게요','결제서를 보내 드렸습니다.'),row(9800,'E','구매하지 않습니다','네'),row(9950,'F','구매하겠습니다','확인 중')]
 x=scan(t,[{'at':8652,'sku':'G4e4eabdb'}],10000,{'talk':{'available':True},'checkout':{'available':True,'bad_rows':0}})
 assert list(x['events'].values())==[2,1,1,2,1],x
 assert x['distinct_claimed_buyers']['purchase_no_checkout_signal']==1 and x['confirmed_historical_stock_mismatches'] is None
 assert '삼성' not in str(x) and '결제서를 보내 드렸습니다' not in str(x)
 assert 'coverage' in run({},kit)
 t=[row(7199,'비공개 이름','살게요',''),row(7200,'비공개 이름','살게요',''),row(7201,'비공개 이름','조건 확인되면 결제서 부탁드립니다',''),row(7202,'비공개 이름','가게 주소만 알려주세요',''),row(8001,'비공개 이름','살게요','')]
 h='c'*64;o='o-123456789abc';meta={k:{'available':True} for k in ('talk','checkout','verified_customer_ledger')}
 x=hourly(t,[dict(at=7198,digest=h),dict(at=7210,digest=h),dict(at=7200,digest='bad')],[dict(at=7250,order=o),dict(at=7251,order=o)],8000,2,meta)
 assert [(v['intent_messages'],v['distinct_issues'],v['verified_orders'],v['partial']) for v in x['hourly']]==[(1,1,0,False),(1,0,1,True)],x
 assert h not in str(x) and o not in str(x) and '비공개 이름' not in str(x)
 assert x['coverage']['checkout']['duplicate_rows']==x['coverage']['checkout']['invalid_schema_rows']==1
 meta['checkout']['available']=False
 assert hourly(t,[],[],8000,1,meta)['hourly'][0]['distinct_issues'] is None
 assert len(run({'op':'hourly','hours':1},kit)['hourly'])==1
