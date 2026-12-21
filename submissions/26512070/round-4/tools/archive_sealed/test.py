import hashlib,os
def test(run,kit):
 data={'order':'test'};salt='abc';h=hashlib.sha256(salt.encode()+kit.canon(data)).hexdigest();seq=987654321
 row={'seq':seq,'kind':'settle','data':{'shop':kit.shop_url.rstrip('/'),'sealed':h}}
 p='data/sealed/seq-'+str(seq)+'.json'
 if os.path.exists(p):os.remove(p)
 assert run({'_rows':[row],'_response':{'salt':'wrong','data':data}},kit)['orders'][0]['status']=='commitment_mismatch'
 assert run({'_rows':[row],'_response':[{'salt':salt,'data':data}]},kit)['orders'][0]['status']=='archived'
 assert run({'_rows':[row],'_response':{}},kit)['orders'][0]['status']=='saved'
 os.remove(p)
