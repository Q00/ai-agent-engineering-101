"""Tight regression for observed 60-second model socket failures; no network."""
import io,json,sys,urllib.request,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[4]/'scripts/round4')]
import agent_kit as kit
import market_runtime as rt
class ModelSocketTimeout(unittest.TestCase):
 def test_exact_desk_only_and_global_transport_unchanged(self):
  original=kit.urllib; original_request=urllib.request; seen=[]
  def provider(req,**kw):
   seen.append((req.full_url,kw['timeout'],req.get_header('Authorization'),req.data))
   return io.BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}')
  with patch.object(original_request,'urlopen',provider),rt.installed(kit):
   model=kit.Model({'llm':{'base':'market'}},'https://fixture.invalid',{'tokens':{'shop':'fresh-synthetic'}})
   self.assertEqual(model.complete([{'role':'user','content':'synthetic request'}]),'ok')
   kit.urllib.request.urlopen(urllib.request.Request('https://fixture.invalid/api/inventory'),timeout=60)
   self.assertIs(urllib.request,original_request)
  self.assertIs(kit.urllib,original)
  self.assertEqual([s[1] for s in seen],[150,60])
  self.assertEqual(seen[0][2],'Bearer fresh-synthetic')
  self.assertEqual(json.loads(seen[0][3])['max_tokens'],4000)
  self.assertEqual(json.loads(seen[0][3])['messages'],[{'role':'user','content':'synthetic request'}])
if __name__=='__main__':unittest.main()
