import importlib.util,json,pathlib,sys,tempfile,unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));import discount_quote as q
class QuotePersistence(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=pathlib.Path(self.tmp.name)
  self.a={'task':'one','ask_ceiling':7000,'price':6500}
  (self.root/q.QUOTES).write_text(json.dumps({'schema':q.QUOTES_SCHEMA,'quotes':{'one':self.a}}))
 def test_busy_lock_rejects_without_touching_quotes(self):
  before=(self.root/q.QUOTES).read_bytes();(self.root/(q.QUOTES+'.lock')).write_text('another-owner')
  with self.assertRaises(ValueError):q.save(str(self.root),dict(self.a,price=6400))
  self.assertEqual((self.root/q.QUOTES).read_bytes(),before);self.assertEqual((self.root/(q.QUOTES+'.lock')).read_text(),'another-owner')
 def test_fsync_failure_cannot_replace_old_quotes(self):
  before=(self.root/q.QUOTES).read_bytes()
  with patch.object(q.os,'fsync',side_effect=OSError('forced fixture durability failure')):
   with self.assertRaises(OSError):q.save(str(self.root),dict(self.a,price=6400))
  self.assertEqual((self.root/q.QUOTES).read_bytes(),before)
  self.assertFalse((self.root/(q.QUOTES+'.lock')).exists())
 def test_same_task_quote_cannot_raise_previous_offered_price(self):
  before=(self.root/q.QUOTES).read_bytes()
  with self.assertRaises(ValueError):q.save(str(self.root),dict(self.a,price=6600))
  self.assertEqual((self.root/q.QUOTES).read_bytes(),before)
if __name__=='__main__':unittest.main()
