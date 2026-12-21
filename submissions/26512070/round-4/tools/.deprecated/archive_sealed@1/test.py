import os,json,uuid,hashlib
def test(run,kit):
    order='sealed-test-'+uuid.uuid4().hex
    args={'_records':[{'order':order,'state':'settled'},{'order':'ignored','state':'reserved'}]}
    result=run(args,kit)
    assert len(result['orders'])==1 and result['orders'][0]['status']=='archived'
    dest='data/sealed/'+hashlib.sha256(order.encode()).hexdigest()+'.json'
    with open(dest) as f:assert json.load(f)['response']['salt']=='test'
    assert run(args,kit)['orders'][0]['status']=='saved'
    os.remove(dest)
