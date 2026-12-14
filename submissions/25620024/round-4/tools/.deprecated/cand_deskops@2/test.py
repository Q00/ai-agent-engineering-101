def test(run,kit):
 lines=[{'sku':'a','name':'나물','grade':'B','units':[{'hours':5,'price':300,'clear':True},{'hours':2,'price':400,'clear':True},{'hours':15,'price':500,'clear':False}]}]
 x=run({'op':'list_clearance_queue','lines':lines},kit)['items']
 assert len(x)==2 and x[0]['hours_left']==2 and x[1]['price']==300
 assert run({'op':'list_clearance_queue','lines':[]},kit)['items']==[]
