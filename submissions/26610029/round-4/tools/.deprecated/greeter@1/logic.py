def run(args, kit):
    text = (args.get('text') or '').lower()
    keys = ['가격', '얼마', 'price', 'buy', '구매', '주문', 'order', '재고', 'stock']
    if any(k in text for k in keys):
        return {'defer': True}
    return {'reply': '어서 오세요, 노랑이네예요! 무엇을 찾으세요? 언제까지 쓰실지, 예산은 얼마인지 알려 주시면 지금 등급과 남은 유통기한, 보증을 확인해서 맞는 물건을 골라 드릴게요.', 'state': 'input_required'}
