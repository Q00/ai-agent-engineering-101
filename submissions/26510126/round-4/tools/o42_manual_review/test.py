def test(run,kit):
 r=run({'index':162,'decision':'buy','skus':['Gtest'],'reason':'시험','missing':True},kit);assert r['row']['skus']==['Gtest'] and 162 not in r['missing']
