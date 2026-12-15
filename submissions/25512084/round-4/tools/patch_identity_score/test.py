def test(run,kit):
    src="def _score(q, name, sku):\n    base = _OLD_SCORE(q, name, sku)\n    qs = set(_SZRE.findall(q))\n    ns = set(_SZRE.findall(name))\n    if base <= 0:\n        if qs and ns and (qs & ns):\n            return 60\n        return base\n    return base + (40 if qs & ns else 0)\n"
    r=run({'_fixture':src},kit)
    assert r=={'changed':True,'unrelated':0,'eggs':65,'idempotent':True},r