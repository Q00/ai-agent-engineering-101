def test(run, kit):
    native = run.native
    now = 1_000_000
    rice = dict(unit='r', sku='G08f8a849', name='쌀 5kg 상등급', grade='B', expires_at=now + 1200)
    fixture = dict(now=now, stock=[rice], inventory={'units': [rice]}, history=[],
                   prices={'r': {'price': 12000}}, reserved={}, state={})
    text = '어서 오세요.\n쌀 5kg (G08f8a849) · 인증 B등급 · 12,000크레딧'
    args = dict(dry=True, fixture=fixture, text=text)
    assert native(args, kit)['planned'] == {'text': text}
    for unverified in (text.replace('B등급', 'A등급'), text.replace('12,000', '11,000'),
                       text.replace('G08f8a849', 'Gab7c8b3d'), '쌀 5kg 재고 있습니다.'):
        assert 'skipped' in native(dict(args, text=unverified), kit)
    fixture['state'] = {'last': now - 1, 'last_stock_post': now - 1}
    assert 'planned' in native(args, kit)
    fixture['history'] = [{'role': 'shop', 'owner': kit.name, 'text': text, 'ts':now-1}]
    assert 'skipped' in native(args, kit)
    fixture['history'] = []
    fixture['reserved'] = {'r': {'until': now + 1}}
    assert 'skipped' in native(args, kit)
    assert 'skipped' in native(dict(args, text='리뷰를 부탁합니다.'), kit)
    assert 'planned' in native(dict(args, text='좋은 후기 감사합니다.'), kit)
    assert 'planned' in native(dict(args, text='후기를 남겨 주셔서 감사합니다.'), kit)
    assert 'skipped' in native(dict(args, text='좋아요 눌러'), kit)


    from types import SimpleNamespace
    from unittest.mock import MagicMock, Mock, patch
    def rows(lo, hi):
        return [dict(id=i, ts=now) for i in range(lo, hi + 1)]

    def fetch(url, *, params):
        call = params["since"]
        result = {0: rows(155, 254), 100: rows(101, 200)}[call]
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: result)

    client = MagicMock()
    client.__enter__.return_value.get = Mock(side_effect=fetch)
    transport = SimpleNamespace(Client=lambda **_: client)
    with patch.dict(native.__globals__, {"httpx": transport}):
        history = native.__globals__["history"]("fixture", now - 86400,
                                               {"from": now - 90000, "cursor": 100, "posts": rows(1, 100)})
    assert {row["id"] for row in history} == set(range(1, 255))
    assert client.__enter__.return_value.get.call_count == 2


_before_approved_post = test
def test(run,kit):
    _before_approved_post(run,kit)
    now=2_000_000
    rice=dict(unit="fixture",sku="G08f8a849",name="쌀 5kg",grade="B",expires_at=now+1200)
    text=("문의 주신 품목 안내입니다.\n쌀 5kg (G08f8a849) · 인증 B등급 · 14,700크레딧\n"
          "공개 시세 중앙값 14,850크레딧\n24시간 보증 · 단골 할인 최대 3% (하한 적용)\n"
          "구매 문의는 lee-sungsoo에게 보내 주세요.")
    prior=dict(id=1400,role="shop",owner=kit.name,text=text,thread=None,ts=now-3601)
    cfg=dict(now=now,stock=[rice],inventory={"units":[rice]},prices={"fixture":{"price":14700}},
             reserved={},state={"last_stock_post":now-2},history=[prior],desk_policy={"regular_discount":.03},
             market_comparisons={"prices":{"G08f8a849":{"B":{"median":14850}}}})
    ask={"dry":True,"fixture":cfg,"text":text}
    assert "planned" in run.native(ask,kit)
    prior["ts"]=now-3599
    assert "1시간" in run.native(ask,kit)["skipped"]
    cfg["history"]=[]
    assert "중앙값" in run.native(dict(ask,text=text.replace("14,850","14,750")),kit)["skipped"]
    assert "최대 3%" in run.native(dict(ask,text=text.replace("3%","8%")),kit)["skipped"]
    cfg.update(notices=[{"id":"fw-23","thread":23,"text":text}],history=[dict(prior,thread=23)])
    assert run.native(dict(ask,notice_id="fw-23"),kit)["post"]==1400
    return "same body 1h only, live draft facts, retry verifies already posted reply"
