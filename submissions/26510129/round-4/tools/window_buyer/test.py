def test(run,kit):
 from logic import judge,stock_cost,shortage
 now=1000
 rice={'kind':'food','shelf_hours':720,'target':4,'price':{'A':18300,'B':17900,'C':15300},'max_cost':{'A':16000,'B':15000,'C':11000}}
 unit=lambda g,c,h:{'sku':'rice','grade':g,'cost':c,'expires_at':now+h*3600}
 assert judge(rice,unit('C',9000,200),now)[0]
 rice['buy']=['A','B']
 assert judge(rice,unit('C',7000,200),now)[2]=='매입 등급 아님'
 assert shortage('rice',rice,[unit('C',7000,200),unit('C',7000,200),unit('B',10000,300)],now)==3
 rice['buy']=[]
 assert shortage('rice',rice,[],now)==0
 tissue={'kind':'goods','buy':['A'],'price':{'A':19900,'B':16500},'max_cost':{'A':17000,'B':14000}}
 assert judge(tissue,{'grade':'B','cost':10000},now)[2]=='매입 등급 아님'
 milk={'kind':'food','shelf_hours':96,'min_hours':62,'buy':['A','B'],'price':{'A':13300,'B':10900},'max_cost':{'A':11000,'B':9500}}
 assert judge(milk,unit('B',9000,70),now)[0]
 assert not judge(milk,unit('B',9000,60),now)[0]
 assert not judge(milk,unit('B',9600,70),now)[0]
 assert stock_cost({'milk':milk},[{'sku':'milk','cost':9000,'expires_at':now+10},{'sku':'old','cost':5000}],now)=={'fresh':9000,'keep':0}
 milk['min_hours']=54
 assert judge(milk,unit('B',9000,55),now)[0]
 assert not judge(milk,unit('B',9000,53),now)[0]
 del milk['min_hours']
 assert not judge(milk,unit('B',9000,60),now)[0]
 assert judge(milk,unit('B',9000,63),now)[0]
 assert run({},kit)=={'testing':True}
