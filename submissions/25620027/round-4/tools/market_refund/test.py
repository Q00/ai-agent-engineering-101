import base64, json, tempfile
from pathlib import Path
from logic import APPROVED, duplicate_proof, ledger, process, refund_once, verify_sale

def warranty_case(base):
    tx='0x'+'a'*64
    item={'order':'o-123456abcdef','buyer':'test','unit':'u1','warranty_hours':12}
    s={**item,'tx_hash':tx,'checkout_hash':'b'*64,'amount':100,'shop_fee':20}
    broke={**item,'hours_after_sale':3}
    proof=verify_sale({'settle':s,'broken':broke},{'credit_wei':10})
    assert proof['wei']==800
    wire=base64.urlsafe_b64encode(bytes.fromhex('b'*64)).decode().rstrip('=')
    assert verify_sale({'settle':dict(s,checkout_hash=wire),'broken':broke},{'credit_wei':10})==proof
    assert verify_sale({'settle':s,'broken':dict(broke,hours_after_sale=13)},{'credit_wei':10}) is None
    payment={'hash':tx,'wei':800,'from':'0x'+'c'*40}
    with tempfile.TemporaryDirectory(dir=base) as d:
        root=Path(d); calls=[]
        def send(*a):
            calls.append(a)
            return '0x'+'d'*64
        assert refund_once(root,proof,dict(payment,wei=801),send,6)=='origin_unverified'
        assert refund_once(root,proof,payment,send,6)=='paid'
        assert refund_once(root,proof,payment,send,6)=='already_recorded'
        assert len(calls)==1 and calls[0][:2]==(payment['from'],800)

def test(run,kit):
    base=Path('state/_test');base.mkdir(parents=True,exist_ok=True)
    warranty_case(base)
    assert run({'op':'audit'},kit)=={'error':'use fixture'} and run({'op':'refund_once'},kit)=={'error':'use fixture'}
    tx,approval=next(iter(APPROVED.items()))
    seq,sender,credits,_=approval
    original='0x'+'b'*64
    sale={'checkout_hash':'c'*64,'tx_hash':original,'amount':credits+210,'shop_fee':210}
    def origin(tx,receipt,shop,digest):
        return receipt if tx['to']==shop and tx['digest']==digest else None
    def read(p,d):
        return json.loads(p.read_text()) if p.exists() else d
    def once(root,proof,payment,send,now):
        out=send(payment['from'],proof['wei'],'0x12')
        (root/'refund-journal.json').write_text(json.dumps({proof['order']:{'status':'paid','tx_hash':out}}))
        return 'paid'
    old={'decode_checkout_hash':lambda x:x,'read':read,'refund_once':once}
    watch={'origin':origin}
    def wire(h,n):
        return [{'to':'shop','digest':'c'*64,'blockNumber':hex(n)},
                {'hash':h,'from':sender,'wei':credits*10**15}]
    source=[*wire(tx,10),*wire(original,9)]
    assert duplicate_proof(tx,approval,sale,source,'shop',14,old,watch)
    assert duplicate_proof(tx,approval,sale,source,'shop',13,old,watch) is None
    assert duplicate_proof(tx,approval,dict(sale,shop_fee=211),source,'shop',14,old,watch) is None
    assert ledger(lambda _: [{'round':4,'kind':'settle','seq':seq,'data':sale}],{tx:approval})==({seq:sale},set())
    def rpc(calls):
        op=calls[0][0]
        return ['0xe'] if op=='eth_blockNumber' else ['0x8','0x8'] if op=='eth_getTransactionCount' else source
    with tempfile.TemporaryDirectory(dir=base) as folder:
        root=Path(folder);sent=[]
        def pay(*args):
            sent.append(args)
            return '0x'+'e'*64
        def attempt(excluded):
            return process(root,{tx:approval},{seq:sale},excluded,rpc,'shop',pay,20,old,watch)[tx]
        assert attempt({tx})['status']=='not_refundable'
        assert attempt(set())['status']=='paid'
        assert attempt(set())['status']=='paid'
        assert len(sent)==1 and sent[0][1]==credits*10**15 and sent[0][0].lower()==sender
