def run(args, kit):
    buyer=args.get('buyer','')
    p=args.get('purchases',0)
    if isinstance(p,list): count=len(p)
    else:
        try: count=int(p)
        except Exception: count=0
    next_no=count+1
    discount=5 if next_no%3==0 else 0
    return {'ok':True,'buyer':buyer,'past_purchases':count,'purchase_number':next_no,'discount_percent':discount,'message':('이번 구매 5% 할인' if discount else f'{next_no}번째 구매')}
