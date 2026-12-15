import importlib.util,pathlib,unittest
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('monitor_forum_test',HERE/'monitor.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ForumStatus(unittest.TestCase):
 def test_scan_is_not_publication_and_owner_text_thread_refs_must_match(self):
  self.assertTrue(hasattr(m,'forum_summary'),'missing verified forum report')
  a={'post_id':9,'status':'POSTED','text':'C등급 7,375 credits','thread':None,'refs':[7],'kind':'ad','ts':100}
  state={'attempts':[a,dict(a,post_id=10,text='다른 내용')],'cursor':99,'decisions':[{'ts':120,'reason':'조건 맞는 문의 없음'}]}
  posts=[{'id':9,'owner':'kimchyoungman','role':'shop','text':a['text'],'thread':None,'refs':[{'seq':7}],'ts':101}, {'id':10,'owner':'other','role':'shop','text':'다른 내용','thread':None,'refs':[7],'ts':102}]
  got=m.forum_summary(state,posts,100)
  self.assertEqual(got['verified_count'],1);self.assertEqual(got['new_posts'],1);self.assertEqual(got['unconfirmed_count'],1);self.assertEqual(got['latest']['id'],9);self.assertEqual(got['last_decision']['reason'],'조건 맞는 문의 없음')
 def test_report_includes_publication_and_hold_reason_without_claiming_failed_collection_zero(self):
  self.assertTrue(hasattr(m,'forum_lines'),'missing forum report rendering')
  got=m.forum_summary({'attempts':[],'decisions':[{'ts':1795685626,'reason':'등급 조건 불일치'}]},[],None)
  text='\n'.join(m.forum_lines(got,[]));self.assertIn('포럼',text);self.assertIn('등급 조건 불일치',text)
  self.assertIn('미확인','\n'.join(m.forum_lines({'ok':False},[])))
 def test_price_comparison_cannot_match_a_numeric_substring(self):
  info={'ok':True,'new_posts':0,'verified_count':1,'ad_count':1,'reply_count':0,'unconfirmed_count':0,'last_decision':None,'latest':{'id':1,'ts':1795685626,'text':'G02f9f99c | 17,375 credits | C등급'}}
  text='\n'.join(m.forum_lines(info,[{'sku':'G02f9f99c','price':7375,'grade':'C','stock':1}]))
  self.assertIn('차이 있음',text)
if __name__=='__main__':unittest.main()
