def test(run,kit):
 assert run({'text':'콩나물'},kit)['state'] in ('completed','input_required')
 assert run({'text':'생수 물'},kit)['state'] in ('completed','input_required')
 assert run({'text':'알 수 없는 상품'},kit)['state']=='input_required'
