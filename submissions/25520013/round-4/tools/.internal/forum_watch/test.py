def test(run, kit):
    now = 1796480000
    post = dict(id=1, author='buyer', ts=now, role='buyer', text='lee-sungsoo 등급이 달랐어요')
    fx = dict(now=now, state={}, notices=[], forum={}, posts=[post], ledger=[], book=[],
              demand=[], approved=[], done=[])
    args = dict(dry=True, fixture=fx)
    facts = run(args, kit)['new'][0]['facts']
    assert facts['settlements'] == facts['refunds'] == '기록 없음'
    assert run(dict(args, done={'id': 1, 'reply': '말씀 주신 내용을 확인했습니다.'}), kit)['notice']['thread'] == 1
    fx['state'] = {}
    assert run(dict(args, done={'id': 1, 'reply': facts['allowed_reply']}), kit)['notice']['thread'] == 1
    fx['state'] = {}
    fx['ledger'] = [dict(ts=now-2, kind='settle', data=dict(shop=kit.shop_url, buyer='buyer',
                         unit='u', sku='rice', grade='C', amount=9120, expires_at=now+100))]
    assert run(args, kit)['new'][0]['facts']['settlements'][0]['price'] == 9120


    concern = "lee-sungsoo 설명엔 상등급, 결제서엔 B등급으로 되어 있어요."
    praise = "lee-sungsoo 감사합니다"
    question = "lee-sungsoo 궁금한 점이 있어요?"
    fx.update(state={}, notices=[], forum={}, posts=[dict(post, id=i, text=text)
              for i, text in enumerate((concern, praise, question), 2)])
    fx["ledger"] = [dict(ts=now-2, kind="settle", data=dict(shop=kit.shop_url, buyer="buyer",
                        unit="edit", sku="rice", name="쌀 5kg 상등급", grade="B", amount=9120))]
    result = run(args, kit)
    items = {r["id"]: r for r in result["new"]}
    assert [items[i]["kind"] for i in (2, 3, 4)] == ["issue", "praise", "question"]
    assert items[2]["facts"]["settlements"][0]["grade"] == "B"
    wrong = "쌀 5kg의 인증 등급은 A등급이고 결제 가격은 9,120크레딧입니다."
    right = "쌀 5kg 상등급은 상품명이며 실제 인증 등급은 B등급입니다. 결제는 9,120크레딧으로 확인했습니다."
    assert "error" in run(dict(args, done={"id": 2, "reply": wrong}), kit)
    assert "error" in run(dict(args, done={"id": 3, "reply": "리뷰를 남겨 주세요"}), kit)
    assert run(dict(args, done={"id": 2, "reply": right}), kit)["notice"]["thread"] == 2
    assert run(dict(args, done={"id": 3, "reply": "방문해 주셔서 감사합니다."}), kit)["notice"]["thread"] == 3
    assert run(dict(args, done={"id": 4, "reply": "어떤 부분이 궁금하신가요?"}), kit)["notice"]["thread"] == 4

    buyer = 'buyer'
    order = 'o-841ebb99166e'
    refund_id = f'r-20261201-kettle-{order}'
    incoming = '0x' + 'a' * 64
    outgoing = '0x5f2d56b9959581ffdb0ea219a8ac7f13156f516fb147506fd7ba43475d00185e'
    target = dict(post, id=129146, text='lee-sungsoo 환불 기록 확인')
    kettle = dict(shop=kit.shop_url, buyer=buyer, order=order, sku='kettle',
                  name='키친아트 전기 주전자', grade='C', amount=20460,
                  tx_hash=incoming)
    greens = dict(shop=kit.shop_url, buyer=buyer, order='o-aabbccddeeff',
                  sku='greens', name='취나물', grade='B', amount=2430)
    fx.update(now=1796622000, state={}, posts=[target], forum={}, ledger=[
        dict(seq=1, ts=1796104927, kind='settle', data=kettle),
        dict(seq=2, ts=1796621200, kind='settle', data=greens),
    ], approved=[dict(id=refund_id, buyer=buyer, credits=20454)],
        done=[dict(id=refund_id, tx=outgoing)])
    wrong = f'확인했습니다. 취나물 B등급 결제 2,430원에 대해 환불 20,454원이 처리됐고, 환불 tx는 {outgoing}입니다.'
    right = f'키친아트 전기 주전자 C등급 결제 20,460원, 환불액 20,454원, 환불 tx: {outgoing}'
    for reply in (
        wrong, '취나물 2,430원, 환불: 20,454원', right.replace('20,460', '20,046'),
        right.replace('20,454', '2,430'), right.replace(outgoing, incoming),
        right.replace('20,454원', '20,454원 및 환불 2,430원'),
    ):
        result = run(dict(args, done={'id': 129146, 'reply': reply}), kit)
        assert 'error' in result and 'notice' not in result, result
        assert fx['state']['items'][0]['status'] == 'new'
    assert run(dict(args, done={'id': 129146, 'reply': right.replace(
        outgoing, '0x5f2d56b9…185e')}), kit)['notice']['thread'] == 129146

    fx['now'] += 3600
    fx['forum'] = {'notices_done': ['fw-129146']}
    result = run(dict(args, done={'id': 129146, 'reply': right, 'correction': True}), kit)
    assert result.get('already_replied') is True and 'notice' not in result, result


_original_test = test
def test(run, kit):
    return _original_test(run.native, kit)

_specific_case_base = test
def test(run, kit):
    _specific_case_base(run, kit)
    t = 1796809772
    post = dict(id=151990, ts=t-300, owner="public-buyer", role="buyer",
                text="오늘 lee-sungsoo에서 새청무쌀 5kg 15,680크레딧에 샀어요. 상품명엔 상등급이라고 되어 있었는데 결제서에는 B등급이더라고요.")
    sale = dict(buyer="public-buyer", shop=kit.name, sku="G08f8a849", grade="B", amount=15680,
                name="독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종")
    fixture = dict(now=t, posts=[post], ledger=[dict(ts=t-500, kind="settle", data=sale)],
                   book=[], demand=[], state={}, forum={}, notices=[], done=[], approved=[])
    reply = "구매해 주셔서 감사합니다. 결제서 기준 실제 등급은 B등급, 가격은 15,680크레딧입니다. 상품명에 상등급으로 표시된 것은 저희 표기 오류라 바로잡겠습니다."
    def submit(text):
        return run.native(dict(dry=True, fixture=fixture, done={"id": 151990, "reply": text}), kit)
    assert "인증 등급 입력 A · 정산 기록 B" in submit(reply.replace("B등급", "A등급"))["error"]
    assert "결제 가격 입력 16,580 · 정산 기록 15,680" in submit(reply.replace("15,680", "16,580"))["error"]
    assert submit(reply)["notice"]["thread"] == 151990

    fixture["notices"] = [{"id": "fw-151990", "thread": 151990, "text": reply, "ts": t}]
    failed = submit("새 본문으로 답하려고 합니다.")
    assert failed["pending_text"] == reply and "retry=true" in failed["error"]
    retry = run.native(dict(dry=True, fixture=fixture, done={"id": 151990, "retry": True}), kit)
    assert retry["notice"]["text"] == reply

    facts = {"settlements": [
        dict(order="o-aabbccddeeff", sku="G08f8a849", grade="B", price=15680, ts=t),
        dict(order="o-112233445566", sku="G08f8a849", grade="B", price=15680, ts=t-3600),
    ]}
    checker = run.native.__globals__["sale_reply_error"]
    assert checker("좋은 후기 감사합니다.", facts) is None
    quote = "B등급 15,680크레딧입니다."
    assert checker(quote, facts) is None
    mixed = dict(settlements=[*facts["settlements"],dict(order="o-998877665544",sku="G08f8a849",
                                                            grade="A",price=18200,ts=t-4000)])
    ambiguity = checker(quote, mixed)
    assert "o-aabbccddeeff" in ambiguity and "o-112233445566" in ambiguity and "15680" in ambiguity
    assert "포럼 글 번호" in checker(quote, facts, selected_order="152363")
    assert checker(quote, facts, selected_order="o-aabbccddeeff") is None

    fixture["state"] = {}
    fixture["window"] = {"window": {"open": False, "opens_at": t+50}}
    for n in range(1, 4):
        gate = run.native(dict(dry=True, fixture=fixture,
                              reply_gate={"id": 151990, "reason": "인증 등급 불일치"}), kit)
        assert bool(gate["hold"]) == (n == 3)
    held = run.native(dict(dry=True, fixture=fixture, reply_gate={"id": 151990}), kit)
    assert held["hold"] == "인증 등급 불일치"
    fixture["now"] = t+50
    cleared = run.native(dict(dry=True, fixture=fixture, reply_gate={"id": 151990}), kit)
    assert cleared["hold"] is None and cleared["failures"] == 0
