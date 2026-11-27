def run(args, kit):
    items = (args or {}).get('items', [])
    if items is None:
        items = []
    return {'count': len(items)}
