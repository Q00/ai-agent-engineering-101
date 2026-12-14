# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Use the existing mini worker only from the common checkout interpreter."""

from pathlib import Path
import re
import runpy
import unicodedata


def _key(value):
    return re.sub(r"[^a-z0-9가-힣]", "", unicodedata.normalize("NFKC", value).casefold())


def old_mini_review(root, args, intent, raw, reason):
    """Run the deployed policy/timeout path; return only whole customer clauses."""
    source = root.parent/"tools/shop_query_dispatch/logic.py"
    dispatch = runpy.run_path(str(source))
    request = {**args, "text": raw}
    prepared = dispatch["prepare"](request, root, current_review=True)
    decision = prepared.get(dispatch["INTERNAL"])
    if not decision or decision[0] != "ok":
        return ()
    names = {
        _key(term) for row in decision[1] if isinstance(row, dict)
        for term in (row.get("item"),row.get("category")) if isinstance(term,str) and len(_key(term)) >= 2
    }
    return tuple(part.strip() for part in intent["turn_clauses"](raw)
                 if any(name in _key(part) for name in names))


def stage_dispatch(source):
    module = "def mod(name):\n    return runpy.run_path('tools/'+name+'/logic.py')"
    begin = "def prepare(args,root):\n    reader=mod('shop_query_reader')"
    named = "    if named(text,(v for v in products if isinstance(v,dict))):"
    prefs = "    arm,card=mod('shop_query_preferences')['info'](root,args,now)"
    handle = "    task=args.get('task_id')\n    raw=str(args.get('text') or '').strip()\n    decision=args.get(INTERNAL)"
    for anchor in (module, begin, named, prefs, handle):
        if source.count(anchor) != 1:
            raise ValueError("the native mini dispatch route differs")
    source = source.replace(module, """def mod(name, root=None):
    prefix = '' if root is None else str(root.parent)+'/'
    return runpy.run_path(prefix+'tools/'+name+'/logic.py')


def checkout_already_interpreted():
    try:
        from checkout_turn_transport import current_server_turn
    except ImportError:
        return False
    return current_server_turn() is not None""", 1)
    source = source.replace(begin, """def prepare(args,root,*,current_review=False):
    if not current_review and checkout_already_interpreted():
        return {k:v for k,v in args.items() if k!=INTERNAL}
    reader=mod('shop_query_reader',root if current_review else None)""", 1)
    source = source.replace(named, """    if (current_review and PAUSE.search(text)
            or not current_review and named(text,(v for v in products if isinstance(v,dict)))):""", 1)
    source = source.replace(prefs, """    arm,card=mod('shop_query_preferences',root if current_review else None)['info'](root,args,now)""", 1)
    return source.replace(handle, """    if checkout_already_interpreted():
        return original({k:v for k,v in args.items() if k!=INTERNAL})
"""+handle, 1)


def stage_preferences(source):
    read = "    cards=runpy.run_path('tools/shop_waiting_options/logic.py')"
    if source.count(read) != 1:
        raise ValueError("the native V1 card reader differs")
    return source.replace(read, "    cards=runpy.run_path(str(root.parent/'tools/shop_waiting_options/logic.py'))", 1)
