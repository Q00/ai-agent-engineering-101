def test(run,kit):
    s="import re\nREFUSE=re.compile(r'결제서.*발급하지|가격만 알려')\ndef handle(q):\n    return bool(REFUSE.search(q))\n"
    r=run({'source':s,'mode':'apply'},kit);assert r['ok'] and r['validated'] and not r['applied'],r
    r=run({'source':'import re\n'},kit);assert not r['ok'],r