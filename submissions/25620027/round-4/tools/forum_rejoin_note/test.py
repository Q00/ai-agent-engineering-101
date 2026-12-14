from logic import PRIMARY

def test(run,kit):
    rows=[{'unit':'a','sku':PRIMARY[0],'kind':'food','name':'계란 20구','grade':'A','price':9000},
          {'unit':'b','sku':PRIMARY[1],'kind':'food','name':'총각김치 2kg','grade':'B','price':8900},
          {'unit':'c','sku':PRIMARY[2],'kind':'food','name':'실큰두부','grade':'C','price':1200}]
    built=run({'op':'compose','rows':rows},kit)['text']
    assert 0<len(built)<=240
    assert '계란 20구 A등급 9,000원' in built and '총각김치 2kg B등급 8,900원' in built
    assert 'C등급' not in built and '실큰두부' not in built
    assert run({'op':'compose','rows':[rows[-1]]},kit)['text'] is None
