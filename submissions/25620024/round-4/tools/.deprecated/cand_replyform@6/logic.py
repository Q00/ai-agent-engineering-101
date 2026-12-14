import json

def run(args, kit):
    name = str(args.get('name', ''))
    grade = str(args.get('grade', '')).strip()
    hours = args.get('hours', '')
    price = args.get('price', '')
    if grade:
        first = f"시장 인증 {grade}등급 · 상품명 표기: {name}"
    else:
        first = f"상품명 표기: {name}"
    return {"line": first, "name": name, "grade": grade, "hours": hours, "price": price}
