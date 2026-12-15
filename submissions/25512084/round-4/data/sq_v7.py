import io
_SRC=open('data/sq_v6.py',encoding='utf-8').read()
# page index is 1-based on the market API; page 0 and 1 return the same first page.
_SRC=_SRC.replace('for pg in range(MAXP):','for pg in range(1,MAXP+1):',1)
_SRC=_SRC.replace("        rows=_find(L) or []\n        if not rows:break","        rows=_find(L) or []\n        if not rows:break\n        if isinstance(L.get('returned_count'),int) and L['returned_count']<len(rows):raise Exception('returned_count_inconsistent')\n        if len(rows)<PS: short_page=True\n        else: short_page=False",1)
_SRC=_SRC.replace("        if new==0:raise Exception('no_progress pg=%d'%pg)","        if new==0:raise Exception('no_progress pg=%d'%pg)\n        if 'short_page' in dir() and short_page:break",1)
assert 'range(1,MAXP+1)' in _SRC
assert 'short_page' in _SRC
_ns={'__name__':'sq_v7'}
exec(compile(_SRC,'data/sq_v6.py.patched','exec'),_ns)
run=_ns['run']
