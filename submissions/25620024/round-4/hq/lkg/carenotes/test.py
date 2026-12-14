def test(run, kit):
    import json, os
    os.makedirs('data', exist_ok=True); old = open('data/care.json', encoding='utf-8').read() if os.path.exists('data/care.json') else None
    open('data/care.json', 'w', encoding='utf-8').write(json.dumps({'김-1': [{'kind': 'refunded', 'amount': 7847, 'tx_hash': '0xabc'}]}))
    try:
        a = run.__globals__['refund_answer']('김-1')
        assert '7,847' in a and '0xabc' in a and a.startswith('김님') and run.__globals__['refund_answer']('박-2') == ''
    finally:
        os.remove('data/care.json') if old is None else open('data/care.json', 'w', encoding='utf-8').write(old)
    g = run.__globals__
    assert g['spec_gap']('우포 계란 60구는 재고가 없고', '한계란 유정란 20구') == '60구 / 20구'
    assert g['spec_gap']('계란 20구를 찾았는데', '한계란 유정란 20구') is None and g['spec_gap']('계란 있나요', '한계란 유정란 20구') is None
    assert run({'customer': '처음 온 손님-zz'}, kit) == {'ok': True, 'open_notes': []}
