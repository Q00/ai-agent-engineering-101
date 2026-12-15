def test(run,kit):
 a={'event_id':'m1','sku':'s1','text':'상품 문의'}
 assert run(a,kit)=={'ok':True,'duplicate':False}
 assert run(a,kit)=={'ok':True,'duplicate':True}
 assert not run({'event_id':'x'},kit)['ok']
