import json, os

def test(run,kit):
    original={'name':'상점','products':[{'sku':'x','price':123,'quantity':2}],'other':{'a':1},'skills':[{'old':True}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(original,f)
    s=[{'id':'one','name':'이름','description':'설명','tags':['상품'],'examples':['예시']}]
    assert run({},kit)['skills']==original['skills']
    assert run({'skills':s},kit)['skills_count']==1
    def read():
        with open('card.json',encoding='utf-8') as f: return json.load(f)
    expected=dict(original,skills=s)
    assert read()==expected
    assert run({'skills':s},kit)['published'] and read()==expected
    for bad in ({'skills':[]},{'skills':s+s},{'skills':[dict(s[0],tags=[2])]},{'skills':[dict(s[0],name='')]},{'other':1}):
        assert 'error' in run(bad,kit) and read()==expected
    os.unlink('card.json')
    assert 'error' in run({'skills':s},kit) and not os.path.exists('card.json')
    with open('card.json','w') as f: f.write('not json')
    assert 'error' in run({'skills':s},kit)
    with open('card.json') as f: assert f.read()=='not json'
