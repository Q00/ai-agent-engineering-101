def test(run, kit):
    from unittest.mock import patch

    call = run.__globals__["_call"]
    name = run.__globals__["TOOL_NAME"]
    if name == "note":
        result = run({"text": ""}, kit)
        assert result.startswith("FAIL:")
    elif name == "buy":
        assert run({"items": [{"sku": "X", "qty": True}]}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"open": False}}):
            result = run({"items": [{"sku": "X", "qty": 1}]}, kit)
        assert result.startswith("FAIL: 공급 창 닫힘")
    elif name == "price":
        assert run({"sku": "X", "grade": "A", "credits": -1}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"units": 2, "min": 1400, "max": 1500}}):
            result = run({"sku": "X", "grade": "A", "credits": 1000}, kit)
        assert result.startswith("OK") and "1,400~1,500크레딧" in result
    elif name == "customers":
        with patch.dict(run.__globals__, {"_call": lambda *args: {"asks": {"X": 2}, "miss": {"X": {"6h": 2}}}}):
            result = run({"mode": "demand"}, kit)
        assert result.startswith("OK") and "X 2건" in result
    else:
        with patch.dict(run.__globals__, {"_call": lambda *args: {"status": 503}}):
            result = run({"mode": "post", "text": "어서 오세요."}, kit)
        assert result.startswith("FAIL: HTTP 503")
    assert run.__globals__["_call"] is call and len(result) <= 800
    return "input and result contract"

_post_baseline = test
def test(run, kit):
    _post_baseline(run, kit)
    from unittest.mock import Mock, patch

    send = Mock(return_value={"post": 43})
    with patch.dict(run.__globals__, {"_call": send}):
        assert run({"mode": "post"}, kit).startswith("FAIL:")
        send.assert_not_called()
        assert "게시 1건" in run({"mode": "post", "text": "어서 오세요."}, kit)
        send.assert_called_once_with("forum_post", {"text": "어서 오세요."}, kit)


    def call(name, args, _kit):
        if name == "forum_watch":
            if "reply_gate" in args:
                assert args["reply_gate"]["id"] == 151990
                return {"hold": None}
            assert args["done"][0]["id"] == 151990
            return {"notice": {"id": "fw-151990"}}
        assert args == {"notice_id": "fw-151990"}
        return {"status": 200, "post": 44}

    with patch.dict(run.__globals__, {"_call": call}):
        for post_id in (151990, "151990", "151990번"):
            assert "답글 ID 44" in run({"mode": "reply", "id": post_id, "text": "확인 감사합니다."}, kit)


_post_recovery_base = test
def test(run, kit):
    fn=run.__globals__["verified_claim"]
    view={"display_snapshot":lambda now:{"live":{("G08f8a849","A",100):("쌀  5kg",{})}}}
    assert fn({"claim":["G08f8a849","A",100]},view,1).startswith("쌀  5kg (G08f8a849)")
    for bad in (["G08f8a849","B",100],["G08f8a849","A",101],[],None):
        assert fn({"claim":bad},view,1) is None
    assert fn({"claim":["G08f8a849","A",100],"text":"혼합"},view,1) is None
    _post_recovery_base(run, kit)
    from unittest.mock import Mock, patch
    publisher = Mock(return_value={"skipped": "재고 불일치"})
    recovery = ['미판매·미예약 2개', '게시 후보 forum {"mode":"post","text":"확인된 문안"}']
    with patch.dict(run.__globals__, {"_call": publisher, "posting_advice": lambda *_: recovery}):
        result = run({"mode": "post", "text": "옛 가격"}, kit)
    assert result.startswith("FAIL: 재고 불일치\n") and all(line in result for line in recovery), result
    publisher.assert_called_once_with("forum_post", {"text": "옛 가격"}, kit)
    return "forum rejection preserves reason, counts and a complete next call"

_menu_cd9b_base=test
def test(run,kit):
    _menu_cd9b_base(run,kit)
    fn=run.__globals__["verified_claim"]
    a,b=["G08f8a849","B",14700],["Gab7c8b3d","C",7470]
    live={tuple(a):("새청무 쌀 5kg",{}),tuple(b):("계란 20구",{})}
    view={"display_snapshot":lambda now:{"live":live}}
    text=fn({"claims":[a,b]},view,0)
    assert text.count(" · 인증 ")==2 and text.count("구매 문의")==0
    for bad in ({"claims":[a,a]},{"claims":[]},{"claims":[a,b],"claim":b},{"claims":[a,b],"text":"x"},{"claims":[a,b[:2]+[True]]},{"claims":[a,b[:2]+[7400]]}):
        assert fn(bad,view,0) is None
    live.pop(tuple(a))
    assert fn({"claims":[a,b]},view,0) is None
    return "model-selected list must match all current offers"

_compact_cd9b=test
def test(run,kit):
    _compact_cd9b(run,kit)
    ns=run.__globals__
    view=dict(recent_tools=lambda *_:[],read=lambda *_:{},post_time=lambda *_:"게시 가능≈04:20",
              forum_wait=lambda *_:0,ROUND_END=100,display_snapshot=lambda *_:dict(live={}),
              menu_choices=lambda *_:[(["G08f8a849","B",14000],"쌀 5kg",50,0)])
    assert '"claims":' in ns["post_menu"](view,1)[-1]
    assert "게시 0건" in ns["post_menu"](view,101)[0]
    view["forum_wait"]=lambda *_:80
    assert "게시 0건" in ns["post_menu"](view,1)[0]
    return "menu is a lookup with explicit timing"

_card_preview_base=test
def test(run,kit):
    from unittest.mock import patch
    _card_preview_base(run,kit)
    ns=run.__globals__
    d=dict(sample=[("쌀","G08f8a849","B",14700)],change=True,signature="sample",note=" 단골 할인 3% 기준")
    calls=[]
    def no_write(name,args,kit):
        calls.append(name)
        return {}
    with patch.dict(ns,_call=no_write,_supply_context=lambda text:text),patch.object(ns["runpy"],"run_path",return_value={"display_snapshot":lambda *_:d}):
        text=ns["_request"](dict(mode="card"),kit)
        line=text.splitlines()[1]
        assert '갱신 0건' in line and '"display":"sample"' in line and '단골 할인 3%' in text
        assert 'FAIL' in ns["_request"](dict(mode="card",display="stale"),kit)
        d["change"]=False
        text=ns["_request"](dict(mode="card"),kit)
        assert '갱신 0건' in text and '전체 교체 선택' not in text
        assert calls==["inventory_sync"]*3
    sample="OK\n판매 후보\n예약 집행 결과\n카드 조회만 · 갱신 0건 · 선택\n교체안 소개에 품목명 포함\n공급 시각"
    out=ns["card_preview_order"](sample)
    assert out.splitlines()[1].startswith("카드 조회만") and sorted(out.splitlines())==sorted(sample.splitlines())
    return "card lookup shows zero writes before the optional confirmation"

_alternate_base=test
def test(run,kit):
    _alternate_base(run,kit)
    ns=run.__globals__
    from unittest.mock import patch
    sku="G08f8a849"
    stock={(sku,"B",14700):1,(sku,"A",18200):1}
    base=[dict(sku=sku,grade="B",credits=14700)]
    d=dict(sample=[("쌀",sku,"B",14700)],live=stock,change=True,intro="쌀",products=base,signature="base")
    sig,products,label=ns["other_grade"](d)
    assert products[0]["grade"]=="A" and base[0]["grade"]=="B" and sig!="base"
    writes=[]
    def stub(name,args,kit):
        if name=="card_writer":writes.append(args)
        return {}
    with patch.dict(ns,_call=stub,_supply_context=lambda text:text),patch.object(ns["runpy"],"run_path",return_value={"display_snapshot":lambda *_:d}):
        fn=ns["_request"]
        call=dict(mode="card",display=sig)
        assert sig in fn(dict(mode="card"),kit) and not writes
        assert "FAIL" in fn(dict(call,intro="x"),kit) and not writes
        fn(call,kit)
        assert writes==[dict(intro="쌀",products=products)]
        del stock[sku,"A",18200]
        assert "FAIL" in fn(call,kit) and len(writes)==1
        fn(dict(mode="card",display="base"),kit)
        assert writes[-1]["products"]==base
    return "separate live grade option and stale offer rejection"


_previous_help_test=test
def test(run,kit):
    from unittest.mock import patch, Mock
    import json
    prior=_previous_help_test(run,kit)
    ns=run.__globals__
    ask=ns["_request"]
    identity=Mock()
    identity.name="lee-sungsoo"
    args={"mode":"payment_help","id":194162}
    row=dict(id="payment-help-194162",thread=194162,text='결제 오류로 불편을 드려 죄송합니다. 먼저 지갑의 송금 내역을 확인해 주세요. 송금 기록이 있거나 처리 중이면 다시 결제하지 마세요. 송금 기록이 없고 구매를 원하시면 새로 문의해 상품·등급·금액과 서명을 확인한 뒤, 유효한 결제서로 buy에 agent "lee-sungsoo"만 지정해 한 번 결제해 주세요.')
    post=Mock(return_value={"post":123})
    with patch.dict(ns,{"_call":post}), patch.object(ns["Path"],"read_text",side_effect=[json.dumps(dict(notices_done=["fw-194162"])),json.dumps([dict(row,text="wrong")]),json.dumps(dict(notices_done=["fw-194162"])),json.dumps([row]),json.dumps(dict(notices_done=[row["id"]]))]),patch.dict(ns,{"_reply":lambda *a,**k:k.get('error') or a[0]}):
        assert "대상이 아닙니다" in ask(dict(args,id=1),identity)
        assert "확인 필요" in ask(args,identity)
        assert "게시 123" in ask(args,identity)
        assert "게시 완료" in ask(args,identity)
        post.assert_called_once_with("forum_post",{"notice_id":row['id']},identity)
    return prior


_reply_recovery_base = test
def test(run, kit):
    import json
    from unittest.mock import Mock, patch

    _reply_recovery_base(run, kit)
    reason = "품목 주장은 품목명 (SKU) · 인증 B등급 · 12,000크레딧 형식으로 적는다"
    args = {"mode": "reply", "id": 8, "text": "재고가 2개 있습니다."}
    gate = {"reply_gate": {"id": 8}}
    failed = {"reply_gate": {"id": 8, "reason": reason}}
    original = {"done": [{"id": 8, "reply": args["text"]}]}
    followup = {"mode": "reply", "id": 8,
                "text": "문의해 주셔서 감사합니다. 가게에 찾으시는 상품과 조건을 남겨 주시면 확인해 안내하겠습니다."}
    completed = {"reply_gate": {"id": 8, "success": True}}
    approved = {"done": [{"id": 8, "reply": followup["text"]}]}
    notice = {"notice_id": "fw-8"}

    def watch(name, request, _kit):
        return {
            ("forum_watch", json.dumps(gate)): {},
            ("forum_watch", json.dumps(original)): {"error": reason},
            ("forum_watch", json.dumps(failed)): {},
            ("forum_watch", json.dumps(approved)): {"notice": {"id": "fw-8"}},
            ("forum_post", json.dumps(notice)): {"post": 9},
            ("forum_watch", json.dumps(completed)): {},
        }[name, json.dumps(request)]

    call = Mock(side_effect=watch)
    dispatch = Mock(return_value=None)
    with patch.dict(run.__globals__, _call=call, _standing_dispatch=dispatch, _supply_context=lambda body: body):
        result = run(args, kit)
        assert result.startswith(f"FAIL: {reason} · 게시 0건 · 확인 안내 선택 → forum ")
        assert [item.args[1] for item in call.call_args_list] == [gate, original, failed]
        correction = json.loads(result.splitlines()[0].split(" → forum ", 1)[1])
        assert correction == followup
        assert "8번 글 답글 ID 9" in run(correction, kit)
        assert [item.args[1] for item in call.call_args_list[3:]] == [gate, approved, notice, completed]

        for outcome, input_args in (
            ({"hold": reason}, args),
            ({}, dict(args, order_id="o-123")),
            ({}, {"mode": "reply", "id": 8, "retry": True}),
        ):
            call.reset_mock(side_effect=True)
            call.side_effect = [{}, {"error": reason}, outcome]
            result = run(input_args, kit)
            assert " → forum " not in result
            assert all(item.args[0] == "forum_watch" for item in call.call_args_list)
    return "reply recovery requires explicit selection and respects hold, orders and retry"


_mixed_post_base = test
def test(run, kit):
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    _mixed_post_base(run, kit)
    shop = SimpleNamespace(name="lee-sungsoo")
    claim = ["G08f8a849", "B", 14700]
    live = {tuple(claim): ("독도사랑 새청무 쌀 5kg", {})}
    wait = Mock(return_value=0)
    view = {
        "display_snapshot": lambda now: {"live": live},
        "read": lambda path, default: default,
        "forum_wait": wait,
    }
    publisher = Mock(return_value={"post": 42})
    mixed = {"mode": "post", "claim": claim, "text": "제출자가 작성한 별도 본문"}
    with patch.dict(run.__globals__, _call=publisher, _standing_dispatch=lambda kit: None,
                    _supply_context=lambda body: body, runpy=SimpleNamespace(run_path=lambda path: view),
                    Path=lambda path: SimpleNamespace(is_file=lambda: True)):
        head = run(mixed, shop).splitlines()[0]
        assert head.startswith("FAIL: text와 claim/claims 혼합 · 게시 0건")
        corrected = json.loads(head.split(" → forum ", 1)[1])
        assert corrected == {"mode": "post", "claim": claim}
        publisher.assert_not_called()

        wait.return_value = 90
        assert "게시 간격 90초 남음" in run(corrected, shop)
        publisher.assert_not_called()

        live.clear()
        assert '후보 조회 → forum {"mode":"menu"}' in run(mixed, shop)
        assert run(corrected, shop).startswith("FAIL:")
        publisher.assert_not_called()

        live[tuple(claim)] = ("독도사랑 새청무 쌀 5kg", {})
        assert '후보 조회 → forum {"mode":"menu"}' in run(dict(mixed, claims=[claim]), shop)
        assert '후보 조회 → forum {"mode":"menu"}' in run(dict(mixed, claim=claim[:2] + [True]), shop)
        assert "가게 계정 불일치" in run(mixed, SimpleNamespace(name="other"))
        publisher.assert_not_called()

        wait.return_value = 0
        assert "게시 1건, ID 42" in run(corrected, shop)
        publisher.assert_called_once_with(
            "forum_post", {"text": "독도사랑 새청무 쌀 5kg (G08f8a849) · 인증 B등급 · 14,700크레딧"}, shop
        )
    return "mixed post recovery requires selection and rechecks availability, interval and identity"


_card_intro_base = test
def test(run, kit):
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    _card_intro_base(run, kit)
    products = [{"sku": "G08f8a849", "grade": "B", "credits": 14700}]
    args = {"mode": "card", "intro": "쌀 재고 10개", "products": products}
    intro_error = "상품 재고·인증 등급·가격은 products에만 적는다"
    stock_error = "중복 품목 또는 실재고·인증 등급·결제 가격 불일치"
    call = Mock(side_effect=[{}, {"error": intro_error}, {}, {"error": stock_error}])
    with patch.dict(run.__globals__, _call=call, _standing_dispatch=lambda _: "확정 0건",
                    _supply_context=lambda body: body + "\n공급 시각 자료 없음",
                    Path=lambda _: SimpleNamespace(read_text=lambda: '{"products": []}')):
        head = run(args, kit).splitlines()[0]
        assert head.startswith("FAIL: " + intro_error)
        assert "카드 갱신 0건" in head and "원래 products 그대로" in head
        correction = json.loads(head.split(" → ", 1)[1])
        assert set(correction) == {"intro"}
        assert args["intro"] == "쌀 재고 10개" and call.call_count == 2
        failed_retry = run(dict(args, **correction), kit)
        assert failed_retry.startswith("FAIL: " + stock_error)
        assert "intro만 교체해" not in failed_retry
        call.assert_called_with("card_writer", dict(correction, products=products), kit)
    return "card intro correction preserves the selection and rechecks live availability"

_before_read_notice=test
def test(run,kit):
    from unittest.mock import patch,Mock
    result=_before_read_notice(run,kit)
    ns=run.__globals__
    def display(args,value):
        call=Mock(return_value=value)
        with patch.dict(ns,{"_call":call,"_supply_context":lambda text:text}):
            text=ns["_request"](args,kit)
        call.assert_called_once_with("forum_watch",{"review_id":args.get("id")},kit)
        return text
    row=dict(id=202366,author="fixture",kind="refund",status="new",text="환불은 25,565크레딧 잘 들어와서 다행입니다.")
    body=display(dict(mode="read",id=202366),dict(new=[row]))
    assert row["text"] in body and "202366번 원문·처리 상태가 같으면 재조회 생략" in body
    assert "새 답글·승인·미지급" in body
    assert "재조회 생략" not in display(dict(mode="read"),dict(new=[row]))
    assert "재조회 생략" not in display(dict(mode="read",id=202366),dict(new=[],error="읽기 실패"))
    return result


_before_card_token_refresh = test
def test(run, kit):
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, call, patch

    _before_card_token_refresh(run, kit)
    scope = run.__globals__
    sku = "G08f8a849"
    products = [dict(sku=sku, grade="B", credits=14700)]
    draft = dict(sample=[("새청무 쌀 5kg", sku, "B", 14700)], change=True,
                 intro="동네 쌀 가게입니다.", products=products, signature="new",
                 live={(sku, "B", 14700): ("새청무 쌀 5kg", {})})
    snapshot = Mock(return_value=draft)
    sync_or_write = Mock(side_effect=[{}, {}, {"card": {"products": products}}])
    original = {"mode": "card", "display": "old"}
    with patch.dict(scope, {
        "_call": sync_or_write,
        "_standing_dispatch": Mock(return_value=None),
        "_supply_context": lambda text: text,
        "Path": Mock(return_value=SimpleNamespace(read_text=lambda: '{"products":[]}')),
        "runpy": SimpleNamespace(run_path=Mock(return_value={"display_snapshot": snapshot})),
    }):
        result = run(original, kit)
        first = result.splitlines()[0]
        assert first.startswith("FAIL: 교체안 변경 · 카드 갱신 0건")
        retry = json.loads(first.split(" → forum ", 1)[1])
        assert retry == {"mode": "card", "display": "new"}
        assert f"{sku} B 14700" in result
        snapshot.assert_called_once()
        sync_or_write.assert_called_once_with("inventory_sync", {}, kit)

        assert "가게 카드 1건 갱신" in run(retry, kit)
        assert sync_or_write.call_args_list[1:] == [
            call("inventory_sync", {}, kit),
            call("card_writer", {"intro": draft["intro"], "products": products}, kit),
        ]

        sync_or_write.side_effect = None
        sync_or_write.return_value = {}
        sync_or_write.reset_mock()
        assert run(dict(retry, products=products), kit).startswith("FAIL: 혼합 입력")
        sync_or_write.assert_called_once_with("inventory_sync", {}, kit)

        draft["signature"] = "changed-again"
        result = run(retry, kit)
        assert '"display":"changed-again"' in result and '"display":"new"' not in result
        draft["change"] = False
        result = run(original, kit)
        assert "현재 선택 가능한 교체안 없음" in result and '"display":' not in result

        draft["live"][(sku, "A", 18200)] = ("새청무 쌀 5kg", {})
        alt, _, _ = scope["other_grade"](draft)
        first = run(original, kit).splitlines()[0]
        assert "다른 등급안" in first and json.loads(first.split(" → forum ", 1)[1])["display"] == alt

        draft.update(sample=[], products=[], live={})
        result = run(original, kit)
        assert "현재 선택 가능한 교체안 없음" in result and '"display":' not in result
        assert all(item == call("inventory_sync", {}, kit) for item in sync_or_write.call_args_list)
    return "stale card tokens expose a fresh explicit selection without writing"

_previous_card_keep=test
def test(run,kit):
    result=_previous_card_keep(run,kit)
    import json
    from unittest.mock import patch
    from types import SimpleNamespace
    ns=run.__globals__
    key=("G02f9f99c","C",5850)
    row=dict(sku=key[0],grade=key[1],price=key[2])
    live={key:("한상궁김치 총각김치 2kg",{})}
    assert "총각김치" in ns["selected_intro"]([row],live)
    assert not ns["selected_intro"]([dict(row,price=6000)],live)
    d=dict(live=live,sample=[("김치",*key)],signature="base",intro="김치",change=True,products=[])
    writes=[]
    def call(name,args,kit):
        if name=="card_writer":writes.append(args)
        return {}
    path=SimpleNamespace(read_text=lambda:json.dumps(dict(products=[row],description="어서 오세요.")))
    with patch.dict(ns,Path=lambda _:path,_call=call,_supply_context=lambda x:x),patch.object(ns["runpy"],"run_path",return_value=dict(display_snapshot=lambda _:d)):
        fn=ns["_request"]
        text=fn(dict(mode="card"),kit)
        arg=json.loads(text.split("안내만 변경 → forum ")[1].splitlines()[0])
        assert not writes
        fn(arg,kit)
        assert writes[0]["products"]==[dict(sku=key[0],grade="C",credits=5850)]
        assert "서명 결제서" in writes[0]["intro"] and "총각김치" in writes[0]["intro"]
        live.clear()
        assert "FAIL" in fn(arg,kit) and len(writes)==1
    return result


_product_name_base = test
def test(run, kit):
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    _product_name_base(run, kit)
    scope = run.__globals__
    sku = "G12345678"
    name = "[가게] 쌀 5kg / 햅쌀 / 상등급 단일품종"
    canonical = "[가게] 쌀 5kg / 햅쌀 /  단일품종"
    units = [{"sku": sku, "name": name}]

    def path(filename):
        if filename == "data/stock.json":
            return SimpleNamespace(read_text=lambda: json.dumps({"units": units}))
        if filename == "card.json":
            return SimpleNamespace(read_text=lambda: "{}")
        return SimpleNamespace(is_file=lambda: False)

    publish = Mock(return_value={"post": 42})
    with patch.dict(scope, Path=path, _call=publish, _standing_dispatch=lambda _: None,
                    _supply_context=lambda text: text):
        tail = f" ({sku}) · 인증 C등급 · 9,940크레딧"
        original = "가게 쌀 5kg" + tail + "\n방문해 주셔서 고맙습니다."
        assert "게시 1건" in run({"mode": "post", "text": original}, kit)
        publish.assert_called_once_with(
            "forum_post", {"text": canonical + tail + "\n방문해 주셔서 고맙습니다."}, kit,
        )
        restore = scope["restore_product_names"]
        assert restore("[가게] 쌀 5kg / 햅쌀 / 단일품종" + tail) == canonical + tail
        assert restore("다른 가게 쌀 5kg" + tail) == "다른 가게 쌀 5kg" + tail
        wrong_sku = original.replace(sku, "G87654321")
        assert restore(wrong_sku) == wrong_sku
        units.append({"sku": sku, "name": "[가게] 쌀 5kg / 묵은쌀"})
        assert restore(original) == original
        assert restore(canonical + tail) == canonical + tail
    return "post restores unique catalog names and preserves claim fields and prose"

_before_verified_receipt=test
def test(run,kit):
    from unittest.mock import patch, Mock
    result=_before_verified_receipt(run,kit)
    ns=run.__globals__
    row=dict(id=202366,kind="refund",status="new",author="buyer",text="원문")
    other=dict(row,id=203878)
    def receipt(r):
        return "202366번 해결 · 수령 확인" if r==row else None
    fake=Mock(return_value=dict(new=[row,other]))
    with patch.dict(ns,dict(_standing_dispatch=lambda kit:None,_call=fake,_supply_context=lambda x:x,Path=Mock(),runpy=Mock(run_path=lambda path:dict(receipt_observation=receipt)))):
        out=run(dict(mode="read",id=202366),kit)
        assert "202366번 해결" in out and "203878번" in out and "관련 글 1건 미답" in out and "재조회 생략" not in out
        fake.assert_called_once_with("forum_watch",{"review_id":202366},kit)
        fake.return_value=dict(new=[dict(row,text="미입금")])
        out=run(dict(mode="read",id=202366),kit)
        assert "미입금" in out and "202366번 해결" not in out
    return result


_before_full_card_retry = test
def test(run, kit):
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock, call, patch

    _before_full_card_retry(run, kit)
    products = [
        {"sku": f"G{index:08x}", "grade": "B", "credits": 12345 + index}
        for index in range(12)
    ]
    original = dict(mode="card", intro="재고 12개", products=products)
    intro_error = "상품 재고·인증 등급·가격은 products에만 적는다"
    stock_error = "중복 품목 또는 실재고·인증 등급·결제 가격 불일치"
    writer = Mock(side_effect=[{}, {"error": intro_error}, {}, {"error": stock_error}])
    formatter = Mock(side_effect=lambda body, **_: body.splitlines()[0] + "\n공급 시각 자료 없음")
    look = {"display_snapshot": lambda _: {"live": {}}, "append_supply": formatter}
    path = SimpleNamespace(is_file=lambda: True, read_text=lambda: '{"products":[]}')
    with patch.dict(run.__globals__, _call=writer, _standing_dispatch=lambda _: "확정 0건",
                    Path=lambda _: path, runpy=SimpleNamespace(run_path=lambda _: look)):
        result = run(original, kit)
        assert result.splitlines()[1].startswith("전체 재제출 → forum ")
        retry = json.loads(result.splitlines()[1].removeprefix("전체 재제출 → forum "))
        assert retry == {"mode": "card", "intro": run.__globals__["_CARD_INTRO_EXAMPLE"],
                         "products": products}
        assert all("전체 재제출" not in entry.args[0] for entry in formatter.call_args_list)
        assert writer.call_args_list == [
            call("inventory_sync", {}, kit),
            call("card_writer", {"intro": original["intro"], "products": products}, kit),
        ]
        result = run(retry, kit)
        assert result.startswith("FAIL: " + stock_error)
        assert "전체 재제출" not in result
        writer.assert_called_with("card_writer", {"intro": retry["intro"], "products": products}, kit)

    assert not run.__globals__["card_intro_retry"](retry["intro"], products + products[:1])
    assert not run.__globals__["card_intro_retry"](retry["intro"], products[:1] * 2)
    return "full card retry survives formatting and is revalidated against live stock"
