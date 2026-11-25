def test(run, kit):
    g = run.__globals__
    assert g['is_ours']({'shop': 'https://x.example/'}, '아마-ZONE', 'https://x.example')
    assert g['is_ours']({'shop': '아마-ZONE'}, '아마-ZONE', None) and not g['is_ours']({'shop': 'https://y'}, '아마-ZONE', 'https://x')
    assert g['is_ours']({'shop': 'https://old.example'}, '아마-ZONE', ['https://new.example', 'https://old.example/'])   # an earlier tunnel URL
    assert g['spec_gap']('우포 계란 60구는 재고가 없고', '한계란 유정란 20구') == '60구 / 20구'
    assert g['spec_gap']('계란 20구를 찾았는데', '한계란 유정란 20구') is None
    L = [{'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 50, 'price': 8000}]}]
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg', 'spec_gap': '60구 / 20구'}], L, None)
    assert '이태식님' in c[0] and '규격과 다릅니다' in c[0]                                    # we told them on the forum: say what differs
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg'}], [], None)
    assert '다른 분께 팔렸습니다' in c[0] and '죄송' in c[0]                                   # it sold out since: say so and apologise
    assert '고쳤습니다' in g['care_lines']('김은선-6a20', [{'kind': 'payment_failed'}], [], None)[0]
    c = g['care_lines']('경병권-eb34', [{'kind': 'missing', 'wanted': ['계란']}], L, None)
    assert '지금은 있습니다' in c[0]                                                          # what they could not find is in now
    c = g['care_lines']('최규환-d79a', [{'kind': 'refunded', 'amount': 7895, 'tx_hash': '0xbb46edddd489781f'}], [], None)
    assert '7,895크레딧은 환불' in c[0] and '죄송' in c[0]                                      # a refund we made: say it first
    assert g['regular_pct']('처음 온 손님-zz')[0] == 0 and g['vip_of']('한 번도 안 온 손님-zz') is None
    assert g['customer_memo']('한 번도 안 온 손님-zz') == ''                                  # nothing on file: nothing invented
    r = run({'customer': '처음 온 손님-zz'}, kit)
    assert r['ok'] and r['purchases'] == 0 and r['care_notes'] == []
