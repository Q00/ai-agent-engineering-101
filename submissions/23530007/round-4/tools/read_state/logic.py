def run(args, kit):
    p = args.get('path','')
    if not p.startswith('state/') or '..' in p:
        return {'error': 'path must be under state/'}
    try:
        s = open(p, encoding='utf-8').read()
    except Exception as e:
        return {'error': str(e)}
    return {'len': len(s), 'text': s[:int(args.get('n', 3000))]}