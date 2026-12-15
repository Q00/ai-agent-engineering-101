import base64,hashlib
from logic import select,morning,epoch,page,sealed,transfer

def reject(f):
 try:f()
 except ValueError:return
 raise AssertionError('accepted bad fixture')
def test(run,k):
 t=epoch('09:00');n='fixture';tok='AAAAAAAA.BBBBBBBB.CCCCCCCCCCCCCCCCCC';h='a3'*32;sku='G12345678'
 x=[{'ts':t,'from':n,'text':'다시 '+tok,'reply':'확인'},{'ts':t,'from':'other','text':'다른 고객','reply':'확인'}];z={'at':t,'sku':sku,'jwt':tok,'price':10000,'claimed_name':n,'digest':h,'unit':'u'};c={'at':t+10,'sku':sku,'price':10000,'name':n,'checkout_digest':h}
 r=select(x,[z],t,n,0);assert r['turn_count']==1 and '[가림]' in r['turns'][0]['text'] and tok not in str(r) and not r['settlement_verified']
 assert not select(x,[z],t,n,1)['turns'];m=morning(x,[z],[c],0);assert m['matched_count']==1 and all(v not in str(m) for v in (h,tok,n,'다른 고객'))
 for zz,cc in (([z,z],[c]),([z],[c,c]),([z],[dict(c,price=201)]),([dict(z,claimed_name='other')],[c]),([z],[dict(c,at=epoch('12:00'))])):assert not morning(x,zz,cc,0)['matches']
 for a in ({'case':0},{'case':True},{'case':1,'path':'spec.md'},{'op':'morning_success','case':1},{'op':'prove_morning','seq':0}):reject(lambda:run(a,k))
 assert run({'op':'morning_page','after':0},k)['error']=='test_no_network'
 own='https://shop.test';tx='0x'+'3'*64;d=dict(shop=own,order='o-123456789abc',checkout_hash=base64.urlsafe_b64encode(bytes.fromhex(h)).decode().rstrip('='),unit='u',sku=sku,amount=10000,shop_fee=310,warranty_hours=72,tx_hash=tx);s=hashlib.sha256(b'salt'+k.canon(d)).hexdigest();p=dict(seq=3,kind='settle',ts=t+10,data=dict(shop=own,order=d['order'],sealed=s));q=dict(seq=3,kind='settle',salt='salt',data=d,sealed=s);z.pop('claimed_name');out,hh,tid,net=sealed(p,q,own,[z],k)
 assert out['sku']==sku and net==9690 and out['talk_link']=='not_established' and all(v not in str(out) for v in (h,tok,tx,d['order']));assert len(page([p],2,own)['candidates'])==1 and not page([p],2,'other')['candidates']
 for pp,qq,zz in ((p,dict(q,seq=4),[z]),(p,dict(q,salt='other'),[z]),(p,q,[z,z]),(p,q,[dict(z,price=1)]),(dict(p,ts=epoch('12:00')),q,[z])):reject(lambda:sealed(pp,qq,own,zz,k))
 mine='0x'+'1'*40;src='0x'+'2'*40;bh='0x'+'4'*64;a=dict(hash=tx,to=mine,blockHash=bh,input='0x'+hh,value=hex(net*10),**{'from':src});b=dict(transactionHash=tx,to=mine,blockHash=bh,status='0x1',**{'from':src});transfer(a,b,hh,tid,net,10,mine)
 for aa,bb in ((dict(a,value='0x1'),b),(dict(a,input='0x'),b),(a,dict(b,status='0x0')),(a,dict(b,to=src))):reject(lambda:transfer(aa,bb,hh,tid,net,10,mine))