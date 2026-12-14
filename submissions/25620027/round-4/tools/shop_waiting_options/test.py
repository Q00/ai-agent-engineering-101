from logic import available_choices
def test(run,kit):
    choices=[{'sku':'apple','unit':'held','kind':'food','name':'사과 2kg','grade':'B'},
             {'sku':'apple','unit':'other','kind':'food','name':'사과 2kg','grade':'A'}]
    options=available_choices(choices,{'apple'},{'held':{'until':200}},{},
         {'text':'사과 B등급인가요?','grade':'B'},
         {'allowed':lambda u,r,n:r.get('grade') in (None,u['grade'])},{},100,
         lambda u,r:{'price':5000},lambda *args:True)
    assert options[0][0]['unit']=='other'
