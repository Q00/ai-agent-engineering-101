def test(run,kit):
 r=run({},kit);assert r['guard'].count('\\\\')==0 and '조건\\s*맞' in r['guard']
