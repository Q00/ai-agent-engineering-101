import json

def run(args, kit):
    obj={"date":"2026-11-26","topic":"포럼 영업 답글","instruction":"포럼에서 물건을 못 구했다는 손님 글에 답글로 영업한다. 사실만 쓴다."}
    with open('owner_policy.json','w',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,separators=(',',':'))
    return {"ok":True,"saved":obj}