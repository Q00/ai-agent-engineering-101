import sys,json,hashlib,time
from pathlib import Path
from decimal import Decimal
root=Path('C:\\Users\\qkrgk\\Projects\\agent-course-round4\\submissions\\26512071\\round-4');d=root/'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565'
sys.path[:0]=[str(d/'COST_PROOF'),str(d/'SALE_NATIVE_OPUS_20261201')]
import check_unit_cost as ck,sale_native as sn,maroo
src=ck.load_sources(root);v=ck.check(src,'u-dd53f4c44960','Ge7c7a1f6');assert v['ok']
tx=maroo.rpc('eth_getTransactionByHash',v['tx_hash']);receipt=maroo.rpc('eth_getTransactionReceipt',v['tx_hash']);assert tx and receipt
assert tx['hash']==receipt['transactionHash']==v['tx_hash'];assert receipt['status']=='0x1'
i=next(x for x in src['intents'] if x['signed_hash']==v['tx_hash'])
assert int(tx['value'],16)==int(i['value']) and tx['input']==i['data_hex'] and int(tx['nonce'],16)==int(i['nonce'])
assert tx['to'].lower()==i['to_addr'].lower()==sn.MARKET_PUBKEY.lower()
assert tx['from'].lower()=='0x8677be9b47622ab64b74c25f56bac5777f2a0ce2'
assert tx['input']=='0x'+hashlib.sha256(v['quote_id'].encode()).hexdigest()
u=next(x for x in src['supplier']['result']['units'] if x['unit']==v['unit'])
assert sn.verify_cert(u,v['sku'],'kimchyoungman');assert sn.cert_grade_consistent(u)
gas=int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16);assert gas==int(v['actual_gas_paid_wei'])
facts_path=Path('C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/readonly-prices-private/proposals/requests/rp-fe78efe54a68531b59322e805b280a08.json')
f=json.loads(facts_path.read_bytes())['facts'];buyers=[x for x in f['buyer_sources'] if x['id']in(54863,54875)]
proof={'status':'partial_cost_verified_not_sale_ready','fresh_chain_transaction_verified':True,'fresh_receipt_verified':True,'market_signed_unit_cert_verified':True,'unit':v['unit'],'sku':v['sku'],'quote':v['quote_id'],'tx_hash':v['tx_hash'],'acquisition_credits':str(Decimal(int(tx['value'],16))/10**15),'actual_gas_credits':str(Decimal(gas)/10**15),'acquisition_plus_gas_credits':str(Decimal(int(tx['value'],16)+gas)/10**15),'storage_included':False,'supplier_invoice_or_cryptographic_tx_to_unit_binding_verified':False,'sale_ready':False,'publication_allowed':False,'buyer_sources':buyers,'observed_unix':time.time()}
(d/'COST_PROOF/PARENT_FRESH_CHAIN_CERT_VERIFICATION.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(proof,ensure_ascii=False))
