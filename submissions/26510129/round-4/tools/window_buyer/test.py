def test(run,kit):
 from logic import judge,stock_cost
 now=1000
 yogurt={'kind':'food','shelf_hours':96,'min_hours':62,'price':{'A':8900,'B':7900},'max_cost':{'A':7711,'B':6811}}
 plan={'yogurt':yogurt}
 old=[{'sku':'old_milk','cost':130000,'expires_at':now+100000}]
 totals=stock_cost(plan,old,now)
 quote={'grade':'A','cost':7000,'expires_at':now+80*3600}
 assert totals['fresh']==0
 assert judge(yogurt,quote,now)[0] and totals['fresh']+quote['cost']<=40000
 assert stock_cost(plan,old+[{'sku':'yogurt','cost':10000,'expires_at':now+3600}],now)['fresh']==10000
 assert not judge(yogurt,{'grade':'C','cost':100,'expires_at':now+80*3600},now)[0]
 assert not judge(yogurt,{'grade':'A','cost':7000,'expires_at':now+60*3600},now)[0]
 assert not judge(yogurt,{'grade':'A','cost':8000,'expires_at':now+80*3600},now)[0]
 assert run({},kit)['testing']
