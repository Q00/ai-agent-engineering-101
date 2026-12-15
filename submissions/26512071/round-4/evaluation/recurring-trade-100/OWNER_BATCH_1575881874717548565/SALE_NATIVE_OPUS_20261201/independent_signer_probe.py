"""Independent acceptance counterexample; ephemeral SDK signer only, no live actor or key."""
import json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import sale_native as sn
import agent_kit,maroo,market_kit

def main():
    before=sn.protected_hashes()
    results=[]
    with tempfile.TemporaryDirectory() as td:
        wallet=maroo.Wallet.generate()
        signer=agent_kit.Signer({'shop':wallet},Path(td))
        try:
            cap=signer.grant('generic_sku_checkout',{'wallet':['sign_jwt'],'identity':['shop']},10)
            for label,payload in [('arbitraryJWT',{'arbitrary':'not-a-checkout'}),('correct_held_sameSKU',{'item':'Ge7c7a1f6','unit':'u-not-released','price':9692}),('TTLexpired',{'item':'Ge7c7a1f6','unit':'u-dd53f4c44960','price':9692,'exp':1})]:
                try:
                    token=signer.do({'cap':cap,'op':'sign_jwt','role':'shop','payload':payload})
                    valid=market_kit.jwt_payload(token,wallet.address)==payload
                    results.append({'case':label,'rejected':False,'ephemeral_signature_verified':valid})
                except Exception as exc:
                    results.append({'case':label,'rejected':True,'error_class':type(exc).__name__})
            signer.revoke(cap)
        finally:
            signer.http.shutdown(); signer.http.server_close()
    report={'production_touched':False,'protected_unchanged':before==sn.protected_hashes(),'cases':results,'verdict':'NOT_ACCEPTED_FOR_DEPLOYMENT','reason':'Author tests substitute arbitrary HTTP bearer rejection for the required arbitrary-payload allowed-capability Signer.do negative. Helper has no signer-thread exact unit/price/TTL gate.'}
    (HERE/'INDEPENDENT_SIGNER_VERDICT.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
    return 0
if __name__=='__main__': raise SystemExit(main())
