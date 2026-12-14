def test(run,kit):
 for amt,expected in [("1원",'가격변경'),("2,706원",'결제서'),("3,000원",'결제서')]:
  r=run({'text':f'허브차 결제서 {amt}','task_id':'price-test'},kit)
  assert r.get('data',{}).get('type')==expected,(amt,r)
  if expected=='결제서': assert r.get('data',{}).get('금액')==2706
