import base64,hashlib,httpx
from logic import extract,classify,aggregate,verify,costs

def test(run,kit):
 assert extract({'in_town':4})==(4,[])
 n,s=extract({'in_town':[{'name':'x','thought':'청소기가 고장 나서 바꿔야 한다.'},{'reason':'계란을 사러 왔다.'}]});assert n==2
 with httpx.Client(transport=httpx.MockTransport(lambda q:httpx.Response(503))) as c:assert classify(c,s)==('keyword_fallback',{'청소기':1})
 assert classify(None,[])==('no_public_thoughts',{})
 x=run({'op':'record','kind':'snapshot','text':'잔고 확인','facts':{'sales':0}},kit);assert x['ok'] and not x['persisted']
 assert not run({'op':'record','kind':'snapshot','text':'x','facts':{'long':'a'*5000}},kit)['ok']
 sku='G84e88e11';ck=b'a'*32;tid='0x'+'b'*64;addr='0x'+'c'*40;other='0x'+'d'*40
 d=dict(order='o1',shop='https://example.com',checkout_hash=base64.urlsafe_b64encode(ck).decode().rstrip('='),unit='u1',sku=sku,amount=800000,shop_fee=10000,tx_hash=tid,name='삼성 건조기')
 h=hashlib.sha256(b'salt'+kit.canon(d)).hexdigest();pub=dict(seq=4,data=dict(order='o1',shop=d['shop'],sealed=h));seal=dict(seq=4,kind='settle',data=d,sealed=h,salt='salt');tx=dict(hash=tid,to=addr,value=hex(790000*10),input='0x'+ck.hex(),blockHash='block',**{'from':other});receipt=dict(transactionHash=tid,to=addr,status='0x1',blockHash='block',**{'from':other});co={ck.hex():('u1',sku,800000)};ca=costs([dict(state='stocked',units=['u1'],sku=sku,total=450000),dict(state='stocked',units=['u2','u3'],sku=sku,total=800000)]);assert len(ca)==1
 z=verify(pub,seal,co,ca,tx,receipt,addr,10,kit);assert z[2]==340000
 for badtx,badseal in [({**tx,'value':'0x1'},seal),(tx,{**seal,'salt':'wrong'}),( {**tx,'input':'0x00'},seal)]:
  try:verify(pub,badseal,co,ca,badtx,receipt,addr,10,kit)
  except ValueError:pass
  else:raise AssertionError('unverified sale')
 now=20000;inq=[dict(at=now-t,item='건조기',claimed_from='a') for t in (1,2,3,3700,10800)];inq+=[inq[0],dict(at=now,item='건조기',claimed_from='Kiro-내부-x')]
 def agg(units,sales=[z],complete=True):return aggregate(inq,sales,units,now,[3,100000],True,complete,{'opens_at':20100})
 x=agg([]);assert x['rows']==[['건조기',3,4,0,1,1,340000]] and x['next_wholesale_candidates'][0]['sku']==sku
 assert not agg([{'name':'다른 건조기','sku':'other'}])['next_wholesale_candidates']
 assert not agg([],complete=False)['next_wholesale_candidates']
 assert not agg([],sales=[('건조기',sku,None,tid,'u1')])['next_wholesale_candidates']
