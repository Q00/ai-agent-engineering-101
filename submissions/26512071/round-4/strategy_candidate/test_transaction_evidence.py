"""Independent synthetic lecture-shape fixtures; no market receipts or wallets."""
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).parent

def wire(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def fixtures():
    body = {'schema':'meshkit.transaction-contract/v1', 'contract_id':'synthetic-only-1',
            'parties':{'seller':'fixture-shop'}, 'offer':{'total':10**25 + 1}}
    contract = {'body':body, 'hash':hashlib.sha256(wire(body)).hexdigest(), 'auth_tags':{}}
    event = {'schema':'meshkit.transaction-event/v1', 'event':'settled',
             'contract_id':body['contract_id'], 'contract_hash':contract['hash'],
             'amount':body['offer']['total'], 'fee':3, 'settled_at':1700000000,
             'platform_auth_tag':'0'*64}
    return json.dumps(contract, indent=2).encode(), json.dumps(event, indent=2).encode()


class EvidenceTest(unittest.TestCase):
    def test_exact_source_bytes_replay(self):
        self.assertTrue((HERE/'transaction_evidence.py').exists(), 'missing append-only evidence implementation')
        import transaction_evidence as journal
        from transaction_replay import replay
        c,e=fixtures()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal.sqlite'
            journal.initialize(p)
            head=journal.append(p, contract=c, event=e, source_ref='synthetic:receipt:1',
                                unit='synthetic_integer_units', expected_head='0'*64)
            result=replay(p, expected_head=head)
            self.assertEqual(result['settled_count'], 1)
            self.assertEqual(result['records'][0]['contract_raw'], c)
            self.assertEqual(result['records'][0]['event_raw'], e)
            self.assertEqual(result['authentication'], 'NOT_VERIFIED')
            self.assertFalse(result['live_market_linkage_verified'])

    def test_negative_bindings_and_append_immutability(self):
        import transaction_evidence as journal
        from transaction_replay import replay
        import sqlite3
        c,e=fixtures()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal.sqlite'; journal.initialize(p)
            head=journal.append(p,contract=c,event=e,source_ref='original',unit='fixture',expected_head='0'*64)
            before=replay(p,expected_head=head)['records'][0]
            self.assertEqual(journal.append(p,contract=c,event=e,source_ref='original',unit='fixture',expected_head=head),head)
            for field,value in [('contract_hash','f'*64),('amount',2),('amount',1.0),('fee',True),('event','failed'),('conditions',{})]:
                altered=json.loads(e); altered[field]=value
                with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                    journal.append(p,contract=c,event=wire(altered),source_ref='bad',unit='fixture',expected_head=head)
            altered=json.loads(c); altered['body']['offer']['total']=4
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                journal.append(p,contract=wire(altered),event=e,source_ref='bad-contract',unit='fixture',expected_head=head)
            with self.assertRaisesRegex(ValueError,'source collision'):
                journal.append(p,contract=c+b' ',event=e,source_ref='original',unit='fixture',expected_head=head)
            mirror=journal.append(p,contract=c,event=e,source_ref='mirror',unit='fixture',expected_head=head)
            view=replay(p,expected_head=mirror)
            self.assertEqual(view['settled_count'],1)
            self.assertEqual(view['records'][0],before)
            self.assertEqual(len(view['records']),2)
            with self.assertRaisesRegex(ValueError,'head mismatch'):
                journal.append(p,contract=c,event=e,source_ref='stale-writer',unit='fixture',expected_head=head)
            changed=json.loads(e);changed['settled_at']-=20
            with self.assertRaisesRegex(ValueError,'distinct settlement'):
                journal.append(p,contract=c,event=wire(changed),source_ref='new-result',unit='fixture',expected_head=mirror)
            db=sqlite3.connect(p)
            try:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute('DELETE FROM evidence WHERE seq=1')
            finally:db.close()
            self.assertEqual(replay(p,expected_head=mirror)['records'][0],before)

    def test_unknown_and_occurrence_time_do_not_reorder_history(self):
        import transaction_evidence as journal
        from transaction_replay import replay
        c,e=fixtures()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal.sqlite';journal.initialize(p)
            head=journal.observe_unknown(p,source_bytes=b'original ambiguous timeout bytes',source_ref='timeout',reason='no original contract mapping',expected_head='0'*64)
            second=journal.append(p,contract=c,event=e,source_ref='receipt',unit='fixture',expected_head=head)
            view=replay(p,expected_head=second)
            self.assertEqual(view['unknown_count'],1)
            self.assertEqual(view['records'][0]['contract_raw'],b'')
            self.assertEqual([r['seq'] for r in view['records']],[1,2])
            self.assertEqual(view['records'][0]['event_raw'],b'original ambiguous timeout bytes')
            with self.assertRaises(FileExistsError):journal.initialize(p)

    def test_replay_detects_raw_tamper_reorder_and_rollback(self):
        import transaction_evidence as journal
        from transaction_replay import replay, replay_rows
        import sqlite3
        c,e=fixtures()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal.sqlite';journal.initialize(p)
            h=journal.append(p,contract=c,event=e,source_ref='one',unit='fixture',expected_head='0'*64)
            h2=journal.append(p,contract=c,event=e,source_ref='two',unit='fixture',expected_head=h)
            db=sqlite3.connect(p)
            try:rows=db.execute('SELECT seq,previous,record_hash,metadata,contract_raw,event_raw FROM evidence ORDER BY seq').fetchall()
            finally:db.close()
            for bad in [rows[::-1],rows[:1],[rows[0],tuple(list(rows[1][:-1])+[e+b' '])]]:
                with self.assertRaises(ValueError):replay_rows(bad,expected_head=h2)
            self.assertEqual(replay(p,expected_head=h2)['settled_count'],1)

    def test_hmac_is_optional_shared_auth_only(self):
        from transaction_replay import validate
        c,e=fixtures();event=json.loads(e);key=b'public-test-only-not-a-service-key'
        event['platform_auth_tag']=hmac.new(key,wire({k:v for k,v in event.items() if k!='platform_auth_tag'}),hashlib.sha256).hexdigest()
        validate(c,wire(event),key)
        with self.assertRaisesRegex(ValueError,'authentication mismatch'):validate(c,e,key)
        self.assertNotIn('conditions',event)

    def test_chain_negative_controls(self):
        from chain_evidence import verify_chain
        import copy
        for field,value in [('chain_id',2),('signer','0x'+'11'*20),('to','0x'+'22'*20),('value_wei',1),('value_wei',1.0),('data','0x00'),('contract_hash','ff'*32),('trusted_rpc_source','attacker')]:
            expect=expected_chain();expect[field]=value
            with self.subTest(field=field):
                result=verify_chain(chain_fixture(),expect)
                self.assertEqual(result['status'],'UNKNOWN')
                self.assertFalse(result['settlement_verified'])
        for change in ['reorg','failed','pending','finality','stale','txhash','sender','signature']:
            proof=copy.deepcopy(chain_fixture())
            if change=='reorg':proof['canonical_block']['hash']='0x'+'cd'*32
            if change=='failed':proof['receipt']['status']=0
            if change=='pending':proof['receipt']=None
            if change=='finality':proof['finalized_number']=7
            if change=='stale':proof['observed_at']=1
            if change=='txhash':proof['transaction_hash']='0x'+'00'*32
            if change=='sender':proof['receipt']['from']='0x'+'00'*20
            if change=='signature':proof['raw_transaction']='0x00'
            with self.subTest(change=change):
                result=verify_chain(proof,expected_chain())
                self.assertEqual(result['status'],'UNKNOWN')
                self.assertGreater(len(result['missing']),1 if change!='signature' else 0)

    def test_model_context_is_compact_provenance_not_payment_permission(self):
        self.assertTrue((HERE/'transaction_context.py').exists(), 'missing actionable context projection')
        import transaction_evidence as journal
        from transaction_context import build_context
        c,e=fixtures()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal.sqlite';journal.initialize(p)
            head=journal.append(p,contract=c,event=e,source_ref='fixture:receipt',unit='synthetic_units',expected_head='0'*64)
            request={'source_ref':'fixture:chain','proof':chain_fixture(),'expected':expected_chain()}
            context=build_context(p,expected_head=head,chain_inputs=[request])
            self.assertEqual(context['payment_status'],'UNKNOWN')
            self.assertEqual(context['next_action'],'READ_ONLY_RECONCILE')
            self.assertEqual(context['events'][0]['source_ref'],'fixture:receipt')
            self.assertNotIn('raw_transaction',wire(context).decode())
            self.assertNotIn('auth_tags',wire(context).decode())
            self.assertFalse(context['spend_authorized'])
            self.assertEqual(context,build_context(p,expected_head=head,chain_inputs=[request]))

    def test_readonly_cli_replays_in_new_process(self):
        import transaction_evidence as journal
        import subprocess, sys
        c,e=fixtures()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'journal.sqlite';journal.initialize(p)
            head=journal.append(p,contract=c,event=e,source_ref='fixture',unit='fixture',expected_head='0'*64)
            cmd=[sys.executable,str(HERE/'transaction_replay.py'),str(p),'--expected-head',head]
            a=subprocess.run(cmd,capture_output=True,check=True).stdout
            b=subprocess.run(cmd,capture_output=True,check=True).stdout
            self.assertTrue(a.strip(),'missing read-only replay CLI output')
            self.assertEqual(a,b)
            self.assertEqual(json.loads(a)['settled_count'],1)

    def test_saved_real_chain_payment_matches_public_checkout_not_contract(self):
        import chain_evidence
        self.assertTrue(hasattr(chain_evidence,'normalize_rpc'), 'missing raw signed-transaction reconstruction/normalizer')
        p=HERE.parent/'evaluation/transaction-evidence-sources';rpc=p/'rpc-with-useragent'
        def result(name):return json.loads((rpc/('rpc-'+name+'.raw')).read_bytes())['result']
        tx=result('eth_getTransactionByHash')
        proof=chain_evidence.normalize_rpc(transaction=tx,receipt=result('eth_getTransactionReceipt'),
                    canonical_block=json.loads((rpc/'rpc-canonical-height.raw').read_bytes())['result'],finalized_block=result('eth_getBlockByNumber'),
                    head=result('eth_blockNumber'),chain_id=result('eth_chainId'),
                    observed_at=100,rpc_source='https://rpc-testnet.maroo.io')
        joins=json.loads((p/'public-identity-bindings.json').read_bytes())['matching_public_joins']
        buyer=next(r['data']['pubkey'] for r in joins if r['data']['role']=='buyer')
        seller=next(r['data']['pubkey'] for r in joins if r['data']['role']=='shop')
        row=next(r for r in json.loads((p/'public-ledger-tail.raw').read_bytes()) if r['seq']==202)
        import base64
        anchor=base64.urlsafe_b64decode(row['data']['checkout_hash']+'=').hex()
        # Public sample is NET to shop: gross amount minus recorded shop_fee.
        # This is an observed specimen, not a universal fee authorization/formula.
        expected={'chain_id':450815,'signer':buyer,'to':seller,'value_wei':(row['data']['amount']-row['data']['shop_fee'])*10**15,
                  'data':'0x'+anchor,'contract_hash':None,'checkout_hash_hex':anchor,
                  'minimum_confirmations':2,'trusted_rpc_source':'https://rpc-testnet.maroo.io',
                  'as_of':100,'max_age':10}
        verified=chain_evidence.verify_chain(proof,expected)
        self.assertEqual(verified['status'],'VERIFIED_NATIVE_TRANSFER_CHECKOUT_ANCHOR',verified)
        self.assertTrue(verified['signature_authority_verified'])
        self.assertFalse(verified['settlement_verified'])
        self.assertTrue(verified['missing_market_settlement_binding'])
        self.assertTrue(all(verified['predicates'].values()))

    def test_source_extracted_event_shape_matches_validator(self):
        from transaction_replay import EVENT_FIELDS
        shape=json.loads((HERE.parent/'evaluation/transaction-evidence-sources/official_event_shape.json').read_bytes())
        self.assertEqual(set(shape['declared_keys']),EVENT_FIELDS)
        self.assertIsNone(shape['event_id_field'])
        c,e=fixtures()
        self.assertEqual(set(json.loads(e)),EVENT_FIELDS)
        self.assertNotIn('conditions',json.loads(e))

    def test_chain_signature_vector_is_not_a_contract_payment(self):
        self.assertTrue((HERE/'chain_evidence.py').exists(), 'missing read-only chain signature/binding verifier')
        from chain_evidence import verify_chain
        result=verify_chain(chain_fixture(), expected_chain())
        self.assertTrue(result['signature_authority_verified'])
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertIn('missing_contract_anchor',result['missing'])
        self.assertFalse(result['settlement_verified'])


# Public signed example from https://eips.ethereum.org/EIPS/eip-155 .
# It is NOT our wallet/transaction. No signing or key generation occurs.
VECTOR='0xf86c098504a817c800825208943535353535353535353535353535353535353535880de0b6b3a76400008025a028ef61340bd939bc2195fe537567866003e1a15d3c71ff63e1590620aa636276a067cbe9d8997f761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83'


def expected_chain():
    return {'chain_id':1,'signer':'0x9d8a62f656a8d1615c1294fd71e9cfb3e4855a4f',
            'to':'0x3535353535353535353535353535353535353535',
            'value_wei':10**18,'data':'0x','contract_hash':None,
            'minimum_confirmations':2, 'trusted_rpc_source':'synthetic:rpc-snapshot',
            'as_of':100, 'max_age':10}


def chain_fixture():
    from eth_utils import keccak
    txhash='0x'+keccak(bytes.fromhex(VECTOR[2:])).hex()
    return {'raw_transaction':VECTOR,'chain_id':1,'rpc_source':'synthetic:rpc-snapshot',
            'observed_at':99,'transaction_hash':txhash,
            'receipt':{'transactionHash':txhash,'status':1,'from':expected_chain()['signer'],
                       'to':expected_chain()['to'],'blockNumber':8,'blockHash':'0x'+'ab'*32},
            'canonical_block':{'number':8,'hash':'0x'+'ab'*32},
            'head_number':10,'finalized_number':8}


if __name__ == '__main__':
    unittest.main(verbosity=2)
