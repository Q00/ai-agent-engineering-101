import re,time

def info(q,inventory,selector,now):
    fail={'reply':'요청 조건을 정확히 확인하지 못했습니다. 상품과 조건을 하나씩 알려주세요. 결제서는 발급하거나 재고를 보류하지 않았습니다.','state':'input_required'}
    if not isinstance(q,str) or any(x in q for x in ('말고','제외','아닌','빼고')): return fail
    if any(x in q for x in ('이상','이내','까지','남은','잔여','기한','예산','최대','이하','원','크레딧')): return fail
    try:
        candidates=selector(q,inventory,now)
        if not isinstance(candidates,list) or len(candidates)!=1:return fail
        x=candidates[0]
        if not isinstance(x,dict) or not isinstance(x.get('name'),str) or x.get('grade') not in ('A','B','C'):return fail
        p=x.get('price');exp=x.get('expires_at')
        if type(p)!=int or p<=0 or not isinstance(exp,(int,float)) or exp<=now:return fail
        return {'reply':x['name']+' | '+x['grade']+'등급 | '+str(p)+'크레딧 | 잔여 '+str(int((exp-now)//3600))+'시간. 재고는 변동될 수 있으며 결제서를 발급하거나 보류하지 않았습니다.','state':'input_required'}
    except Exception:return fail

def run(args,kit):
    now=time.time(); inv=[{'name':'취나물','grade':'B','price':2190,'expires_at':now+90000}]
    return info('취나물 B등급 가격만 알려주세요. 결제서는 필요 없습니다.',inv,lambda q,i,n:i,now)
