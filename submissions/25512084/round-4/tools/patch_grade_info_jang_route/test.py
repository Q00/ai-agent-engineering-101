def test(run,kit):
 p=run.__globals__['patch'];s='def run(args):\n    args=_generic_jang_alias(args)\n    args=_dadam_alias(args)\n    return args\n';o=p(s);assert p(o)==o and 'args=_generic_jang_alias(args)' not in o
 assert run({},kit)['ok']