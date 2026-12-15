def test(run,kit):
 test_quick_meal(run,kit)
 test_input_variants(run,kit)
 test_all(run,kit)
 import time
 g=run.__globals__;old_get=g['httpx'].get;old_time=g['time'].time
 class R:
  def raise_for_status(self):pass
  def json(self):return {'balance':99,'units':[{'sku':'G1','name':'긴 상품','grade':'B','cost':30,'expires_at':1007200},{'sku':'G1','name':'긴 상품','grade':'C','cost':20,'expires_at':None},{'sku':'G2','name':'차','grade':'A','cost':5,'expires_at':1010800}]}
 g['httpx'].get=lambda *a,**k:R();g['time'].time=lambda:1000000
 try:
  x=run({},kit);assert x['ok'] and x['balance']==99 and x['total_skus']==2 and x['total_units']==3
  a=[v for v in x['items'] if v['sku']=='G1'][0];b=[v for v in x['items'] if v['sku']=='G2'][0]
  assert a['ABC']=='0/1/1' and a['min_sell_price']==min(g['_compute_price']({'grade':gr,'cost':cost},1000000,g['_load_policy']())[0] for gr,cost in [('B',30),('C',20)]) and a['min_h']==2 and b['ABC']=='1/0/0' and b['min_h']==3
 finally:g['httpx'].get=old_get;g['time'].time=old_time

_TEST_Y=[{'query': '조리 생선 반찬', 'min_hours_left': 72, 'ready_to_eat': True}, {'query': '김치', 'size': '1kg 안팎', 'min_hours_left': 168}, {'query': '찌개용 일반 두부'}, {'query': '제철 채소'}]
_TEST_L=[{'query': '생선', 'grade_in': ['A', 'B'], 'min_hours_left': 168}, {'query': '두유', 'size': '190~200mL', 'grade_not': ['C'], 'min_hours_left': 168}, {'query': '쌀·잡곡', 'size': '5~10kg'}]

def test_all(run, kit):
    import types
    g=run.__globals__
    tests_clock=g["time"].time
    tests_get=g["httpx"].get
    test_gloss=g["_glossary"]
    now=1795960000
    def u(i,name,grade,h,cat,cost=3000):
        return dict(sku=f"G{i:08x}",unit=f"u{i}",name=name,grade=grade,hours_left=h,
                    kind="food",category=cat,cost=cost,list_price=10000)
    units=[
        u(1,"순살 연어 구이 240g","A",200,"식품>해산물>가공/조리 생선"),
        u(2,"볶음용 지리멸치 150g","B",300,"식품>해산물>가공/조리 생선"),
        u(3,"배추김치 2kg","B",210,"식품>김치/반찬/즉석요리>김치"),
        u(4,"국산콩 연두부 5팩","A",30,"식품>김치/반찬/즉석요리>반찬/젓갈"),
        u(5,"국내산 부추 1kg","B",16,"식품>야채/과일>신선야채(부패주의)"),
        u(6,"두유 190ml x 24개","A",169,"식품>계란/유제품>우유/두유",4800),
        u(7,"두유 200ml","C",300,"식품>계란/유제품>우유/두유"),
        u(8,"2026년 햅쌀 2kg","B",200,"식품>시리얼/곡물/콩류>곡물"),
        u(9,"국내산 시금치 1kg","C",0.7,"식품>야채/과일>신선야채(부패주의)"),
        u(10,"보드게임","A",999,"가전"),
        u(11,"돌김자반볶음","A",400,"식품>해산물>가공/조리 해조류"),
    ]
    units.append(dict(units[5],unit="u6-high",cost=5700,hours_left=185))
    docs={"G00000005":{"category":"fixture","market_category":units[4]["category"]},
          "G0000000a":{"standard_item":"카드게임","market_category":"가전","search_keywords":["카드 놀이"]}}
    requests=[]
    def get(url, **kwargs):
        requests.append((url,kwargs.get("timeout")))
        return types.SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"units":units})
    fake=types.SimpleNamespace(market="https://market.ourolabs.ai",token=lambda _:"fixture")
    try:
        g["httpx"].get=get
        g["time"].time=lambda:now
        g["_glossary"]=lambda _:(docs,{"카드놀이":{"가전"}})
        a=run({"items":_TEST_Y},fake)["items"]
        assert [x["status"] for x in a]==["found","none","none","found"],a
        assert a[0]["matches"][0]["name"]=="순살 연어 구이 240g" and a[1]["alternative"]["reasons"]==["규격 불일치"],a
        assert "찌개용 일반 두부가 아님" in a[2]["alternative"]["reasons"],a
        assert all("시금치" not in x["summary"] for x in a)
        c=run({"items":_TEST_L},fake)["items"]
        assert [x["status"] for x in c]==["found","found","none"],c
        assert "돌김자반" not in c[0]["summary"]
        soy=c[1]["matches"]
        assert len(soy)==1 and soy[0]["count"]==2 and soy[0]["hours_left"]==[169,185],c
        assert soy[0]["price"]==g["_compute_price"](units[-1],now,g["_load_policy"]())[0]
        assert "규격 불일치" in c[2]["alternative"]["reasons"]
        assert len(requests)==2 and all(url.endswith("/api/inventory") and timeout==7 for url,timeout in requests)
        assert run({"items":[{"query":"카드 놀이"}]},fake)["items"][0]["status"]=="found"
        assert run({"items":[{"query":"카드게임"}]},fake)["items"][0]["status"]=="found"
        assert not run({"items":[{"query":"김치"}]*9},fake)["ok"]
        assert run({"items":[{"query":"김치","grade_in":["D"]}]},fake)["items"][0]["status"]=="invalid"
        assert run({"items":[{"query":"김치","ready_to_eat":"bogus"}]},fake)["items"][0]["status"]=="invalid"
        assert all(0<len(x["summary"].splitlines())<=3 for x in a+c)
    finally:
        g["httpx"].get=tests_get
        g["time"].time=tests_clock
        g["_glossary"]=test_gloss


def test_input_variants(run,kit):
    from types import SimpleNamespace
    g=run.__globals__
    original=g["httpx"].get
    orig_gloss=g["_glossary"]
    orig_hold=g["_read_holds"]
    now=g["time"].time()
    tofu={"sku":"Gd0204ca5","unit":"tofu","name":"안동생명콩 국산콩 연두부 300g×5팩","grade":"B",
          "cost":5230,"list_price":10000,"kind":"food","expires_at":now+96*3600}
    filler={"sku":"G12345678","unit":"filler","name":"국산 일반 냉장 두부 300g","grade":"B",
            "cost":3000,"list_price":7000,"kind":"food","expires_at":now+80*3600}
    try:
        g["httpx"].get=lambda *a,**k:SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"units":[tofu,filler]})
        g["_glossary"]=lambda *a:({}, {})
        g["_read_holds"]=lambda *a:{}
        for query,size in (("냉장 두부",10),("두부",1),("두부","1")):
            row=run({"items":[{"query":query,"size":size}]},kit)["items"][0]
            assert row["status"]=="invalid" and row["example"]["quantity"]==1 and "300g" in row["summary"],row
        opt={"query":"찌개용 일반 냉장 두부","quantity":"1","size":"300g","min_hours_left":"3일","grade_in":"B등급"}
        row=run(opt,kit)["items"][0]
        assert row["status"]=="found" and row["matches"][0]["sku"]==filler["sku"],row
        hint=row["matches"][0]["checkout_hint"]
        assert hint["sku"]==filler["sku"] and hint["grade"]=="B" and hint["quantity"]==1 and "72시간" in hint["text"],row
        g["httpx"].get=lambda *a,**k:SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"units":[tofu]})
        row=run(opt,kit)["items"][0]
        assert row["status"]=="none" and "일반 두부" in row["alternative"]["reasons"][0],row
        assert "checkout_hint" not in row["alternative"]
        assert run({"items":'["두부"]'},kit)["items"][0]["status"]=="found"
    finally:
        g["httpx"].get=original
        g["_glossary"]=orig_gloss
        g["_read_holds"]=orig_hold


def test_quick_meal(run,kit):
    import types
    g=run.__globals__
    get=g["httpx"].get
    states={n:g[n] for n in ("_glossary","_read_holds")}
    def u(s,n):
        return {"sku":s,"unit":s,"name":n,"grade":"A","kind":"food","hours_left":200,"cost":1000,"list_price":4000}
    units=[u("G0033fd0a","뼈없는 갈비탕 750g X 10봉"),u("Gca37a3a4","햇반 찰기가득 쌀밥 210g x 12"),
           u("G11111111","후추 양념 200g")]
    try:
        g["httpx"].get=lambda *a,**k:types.SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"units":units})
        g["_glossary"]=lambda _:({}, {})
        g["_read_holds"]=lambda _:{}
        out=run({"items":[{"query":"즉석조리식품","ready_to_eat":True,"size":"small"},{"query":"세탁세제","size":"any"}]},kit)
        assert out["items"][0]["status"]=="none" and out["items"][0]["alternative"]["sku"] in ("G0033fd0a","Gca37a3a4"),out
        assert out["items"][1]["status"]=="none",out
        out=run({"query":"한 끼용 즉석조리식품"},kit)
        assert {x["sku"] for x in out["items"][0]["matches"]}=={"G0033fd0a","Gca37a3a4"},out
        assert "가열" in out["summary"] and "후추" not in out["summary"]
        print("Prepared-meal replay: Galbitang and Hetbahn; small-pack results are clearly labeled alternatives")
    finally:
        g["httpx"].get=get
        g.update(states)
