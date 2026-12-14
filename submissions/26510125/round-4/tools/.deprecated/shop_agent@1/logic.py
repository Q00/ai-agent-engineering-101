import json

def run(args, kit):
    text=(args.get('text') or '').strip()
    low=text.lower()
    if any(x in text for x in ['토퍼','침대','매트']) or any(x in low for x in ['g006cebbb','topper']):
        reply='양털 토퍼 S사이즈가 있습니다. A급 1개는 29,900원, B급 1개는 24,900원입니다. A급은 상태 양호, B급은 등급 B이며 상태를 그대로 확인해 드립니다. 어느 등급을 원하시나요?'
        return {'reply':reply,'state':'input_required'}
    if any(x in text for x in ['A급','에이급']):
        return {'reply':'A급 토퍼 1개 29,900원입니다. 구매하시려면 “A급 구매”라고 말씀해 주세요.','state':'input_required'}
    if any(x in text for x in ['B급','비급']):
        return {'reply':'B급 토퍼 1개 24,900원입니다. 구매하시려면 “B급 구매”라고 말씀해 주세요.','state':'input_required'}
    return {'reply':'현재 판매 중인 상품은 양털 토퍼 S사이즈입니다. A급 29,900원, B급 24,900원이며 어느 등급을 찾으시는지 말씀해 주세요.','state':'input_required'}
