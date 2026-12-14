from logic import confirmation_audit, isolated_payment_skus, filter_disputed
import json

def test(run, kit):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import httpx
    with TemporaryDirectory(dir='state' if Path('state').is_dir() else None) as path:
        area=Path(path)
        state=area/'state'
        scope=state/'home-pay/G0d8316fb'
        scope.mkdir(parents=True)
        fixture=b'{"error":"test 402","message":"full fixture","info":[1,2,3]}'
        pre=httpx.Response(402,json={'quote':'mock-token'})
        rejected=httpx.Response(402,content=fixture)
        notes=[]
        send=confirmation_audit(lambda body:pre if 'sku' in body else rejected,state,lambda:1,notes.append)
        assert send({'sku':'G0d8316fb'}) is pre
        assert not list(scope.glob('confirm-402-*.json'))
        assert send({'quote':'mock-token','tx_hash':'mock-only'}) is rejected
        file,=scope.glob('confirm-402-*.json')
        assert file.read_bytes()==fixture
        assert file.stat().st_mode&0o777==0o600
        assert 'error=test 402' in notes[0]
    detect=isolated_payment_skus
    with TemporaryDirectory(dir='state' if Path('state').is_dir() else None) as temp:
        root=Path(temp)
        egg,tofu='Gab7c8b3d','G5c96ee78'
        marker=root/'home-pay'/egg/'supply-payment.json'
        marker.parent.mkdir(parents=True)
        marker.write_text(json.dumps({'sku':egg,'total':9148,'blocked':'shop_transfer_uncertain'}))
        assert detect(root)=={egg}
        context={lane:[(egg,1),(tofu,1)] for lane in ('plan','confirmed','floor','regular','trial')}
        context.update(blocked=True,brake={'primary_ab':[{'sku':egg},{'sku':tofu}],
                     'long_stock':{'orders':[(egg,1),(tofu,1)]}},booked={egg:1,tofu:1},demand={egg:1,tofu:1})
        result={'plan':[{'sku':egg},{'sku':tofu}]}
        filter_disputed(detect(root),context,result)
        assert not context['blocked'] and context['regular']==[(tofu,1)] and context['demand']=={tofu:1}
        assert result['isolated_pending_skus']==[egg] and marker.is_file()
        (root/'supply-payment.json').write_text('{}')
        assert detect(root) is None


prior_test = test

def test(run, kit):
    prior_test(run, kit)
    from logic import confirm_sent
    from pathlib import Path
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir='state' if Path('state').is_dir() else None) as temp:
        def unexpected(*args):
            raise AssertionError('no network for empty plan')
        assert confirm_sent(Path(temp), kit, unexpected, unexpected)=={'confirmation':'not_due'}
