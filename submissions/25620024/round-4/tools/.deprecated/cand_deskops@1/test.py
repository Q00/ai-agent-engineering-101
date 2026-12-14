def test(run,kit):
 p={'generated_at':100,'valid_seconds':100,'items':[{'sku':'T','name':'두부','qty':1,'max_unit_cost':100}]}
 i={'restock':{'open':True},'units':[]}
 assert run({'op':'check_tofu_restock','plan':p,'inventory':i,'now':101},kit)['items'][0]['sku']=='T'
 i['units']=[{'sku':'T','unit':'u','grade':'A','expires_at':150}]
 assert run({'op':'check_tofu_restock','plan':p,'inventory':i,'now':101},kit)['items']==[]
 assert run({'op':'check_tofu_restock','plan':p,'inventory':i,'now':201},kit)['items']==[]
