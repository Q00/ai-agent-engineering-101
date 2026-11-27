def run(args, kit):
    s = open('tools/restock/logic.py', encoding='utf-8').read()
    if 'RESTOCK_BASE' in s:
        return {'already_wrapper': True}
    if not kit.testing:
        open('state/restock_base.py', 'w', encoding='utf-8').write(s)
    return {'len': len(s)}
