import importlib.util,pathlib,unittest
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('sales_monitor',HERE/'monitor.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def event(seq,rid,scope,text,kind='utterance',answers=None):
 p={'text':text,'channel':'a2a_handler'}
 if answers:p['answers']=answers
 return dict(seq=seq,id=rid,scope=scope,kind=kind,source='official_handler_call',event_at=1000+seq,payload=p)
class Inquiries(unittest.TestCase):
 def test_real_inquiries_dedupe_conversations_exclude_probes_and_link_answers(self):
  self.assertTrue(hasattr(m,'inquiry_summary'),'missing inquiry reporting feature')
  rows=[event(1,'handler_in:a','one','배추김치 있나요?'),event(2,'handler_out:a','one','재고가 있습니다.','handler_outcome','handler_in:a'),event(3,'handler_in:b','one','할인도 되나요?'),event(4,'handler_out:b','one','조건 확인이 필요합니다.','handler_outcome','handler_in:b'),event(5,'handler_in:c','probe','운영진단'),event(6,'handler_in:d','two','갈비를 문의합니다.')]
  got=m.inquiry_summary(rows,{'probe'},2)
  self.assertEqual((got['turns'],got['conversations'],got['new_turns'],got['new_conversations_touched']),(3,2,2,2))
  self.assertEqual(got['cursor'],6);self.assertEqual(got['latest'][1]['reply'],'조건 확인이 필요합니다.');self.assertEqual(got['latest'][0]['reply'],'응답 기록 미확인')
 def test_report_has_separate_inquiries_and_does_not_call_collection_failure_zero(self):
  self.assertTrue(hasattr(m,'inquiry_lines'),'missing inquiry report rendering')
  lines=m.inquiry_lines({'ok':True,'new_turns':2,'new_conversations_touched':1,'turns':8,'conversations':3,'latest':[{'at':1795672295,'question':'할인 가능한가요?','reply':'조건 확인 중'}]})
  text='\n'.join(lines);self.assertIn('문의',text);self.assertIn('2개',text);self.assertIn('할인 가능한가요?',text);self.assertIn('조건 확인 중',text)
  failed='\n'.join(m.inquiry_lines({'ok':False,'cursor':9}));self.assertIn('미확인',failed);self.assertNotIn('0건',failed)
if __name__=='__main__':unittest.main()
