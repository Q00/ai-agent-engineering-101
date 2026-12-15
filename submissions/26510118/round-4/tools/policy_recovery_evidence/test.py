import logic as m
from unittest.mock import patch

def test(run,kit):
 with patch.object(m,'P',None):assert run({'before':10},kit)['error']=='test_file_access_disabled'
 lines=[b'{"at":1,"text":"restock_targets"}',b'{"at":10,"text":"restock_targets"}',b'{"at":5,"text":"restock_targets"}',b'{"at":3,"text":"irrelevant"}',b'{broken']
 out=m.pick(lines,10,0)
 assert [r['at'] for r in out['records']]==[5,1] and out['bad_lines']==1 and out['next_offset'] is None