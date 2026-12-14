from logic import rank

def test(run,kit):
 a=dict(category='c',list_price=20000,sku='s',name='n',kind='goods'); d=[dict(category='c',median_price=25000)]
 assert rank([a,a],d,'c')[0]['sku']=='s'
 assert len(rank([a,a],d,''))==1
 assert rank([dict(a,kind='food',shelf_hours=48)],d,'')==[]