def run(args, kit):
    try:
        s = open('state/shop_a2a_v9.py', encoding='utf-8').read()
    except Exception as e:
        return {'err': str(e)}
    a = int(args.get('start', 0)); n = int(args.get('n', 1800))
    return {'t': s[a:a+n]}