def test(run,kit):
 holder={'sku':'G0026722f','unit':'u-holder','grade':'B'}
 tea={'sku':'G0746760c','unit':'u-tea','grade':'A'}
 assert run({'op':'revision'},kit)['revision']=='storefront-product-inquiries-v4'
 assert 'G0026722f' in run({'text':'뭐 파세요?','mock_inventory':{'units':[holder]}},kit)['reply']
 assert run({'text':'둥굴레차 두 개 살게요','mock_inventory':{'units':[tea]}},kit)['state']=='input_required'
 assert run({'text':'둥굴레차 하나 살게요','mock_inventory':{'units':[tea]}},kit)['state']=='completed'
 for text in ("키친타월 걸이 1개 구매하고 싶어요", "키친타월 걸이 하나 살게요"):
  result=run({"text":text,"mock_inventory":{"units":[holder]}},kit)
  assert result["state"]=="completed" and result["data"]["checkout_jwt"], text
 for text in ("키친타월 걸이 가격과 재고를 알려주세요", "키친타월 걸이 1개 구매하고 싶지 않아요", "키친타월 걸이 2개 구매하고 싶어요"):
  result=run({"text":text,"mock_inventory":{"units":[holder]}},kit)
  assert result["state"]=="input_required" and not result.get("data"), text
 import base64
 import json

 holder={'sku':'G0026722f','unit':'u-holder','grade':'B'}
 bag={'sku':'Gcab5371f','unit':'u-bag','grade':'A'}
 stock={'units':[holder,bag]}
 for text in ('키친타월 걸이 두 개 살게요','키친타월 걸이 2개 살게요','키친타월 걸이 10개 살게요'):
  result=run({'text':text,'mock_inventory':stock},kit)
  assert result['state']=='input_required' and not result.get('data'), text
  assert '한 번에 1개만' in result['reply'], text
 for text in ('키친타월 걸이 구매하고 싶지 않아요','키친타월 걸이 재고와 가격을 알려주세요'):
  result=run({'text':text,'mock_inventory':stock},kit)
  assert result['state']=='input_required' and not result.get('data'), text
 for text,sku,unit in (('키친타월 걸이 1개 구매하고 싶어요','G0026722f','u-holder'),('이케아 이스타드 지퍼백 하나 살게요','Gcab5371f','u-bag')):
  result=run({'text':text,'mock_inventory':stock},kit)
  assert result['state']=='completed', text
  content=result['data']['checkout_jwt'].split('.')[1]
  payload=json.loads(base64.urlsafe_b64decode(content+'='*(-len(content)%4)))
  assert payload['item']==sku and payload['unit']==unit, text
 result=run({'text':'지퍼백 하나 살게요','mock_inventory':{'units':[holder]}},kit)
 assert result['state']=='input_required' and not result.get('data')
 rice={"sku":'G08f8a849',"unit":"u-rice","grade":"B"}
 fixture={"units":[holder,bag,rice]}
 out=run({"text":"독도사랑 새청무 쌀 5kg 하나 살게요","mock_inventory":fixture},kit)
 assert out["state"]=="completed"
 raw=out["data"]["checkout_jwt"].split(".")[1]
 payload=json.loads(base64.urlsafe_b64decode(raw+"="*(-len(raw)%4)))
 assert payload["item"]=='G08f8a849' and payload["price"]==12500 and payload["unit"]=="u-rice"
 for text in ("새청무 쌀 5kg 두 개 살게요","독도사랑 새청무 쌀 5kg 2개 살게요"):
  out=run({"text":text,"mock_inventory":fixture},kit)
  assert out["state"]=="input_required" and not out.get("data") and "한 번에 1개만" in out["reply"]
 out=run({"text":"새청무 쌀 5kg 하나 살게요","mock_inventory":{"units":[holder,bag]}},kit)
 assert out["state"]=="input_required" and not out.get("data")
 out=run({"text":"판매 중인 상품을 알려주세요","mock_inventory":{"units":[holder,bag]}},kit)
 assert 'G08f8a849' not in out["reply"]
 out=run({"text":"판매 중인 상품을 알려주세요","mock_inventory":fixture},kit)
 assert 'G08f8a849' in out["reply"]
