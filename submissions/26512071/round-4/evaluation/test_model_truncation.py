"""Model responses must expose safe truncation metadata and recover budget."""
import io,json,sys,urllib.request,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[4]/'scripts/round4')]
import agent_kit as kit
import market_runtime as rt
class Truncation(unittest.TestCase):
 def test_length_is_not_silently_treated_as_a_complete_action(self):
  bodies=[];logs=[]
  def provider(req,**kw):
   bodies.append(json.loads(req.data));short=len(bodies)==1
   obj={'choices':[{'finish_reason':'length' if short else 'stop','message':{'content':'SECRET-CONTENT-PARTIAL' if short else '{"action":"sleep","args":{}}'}}],'usage':{'completion_tokens':4000 if short else 5000}}
   return io.BytesIO(json.dumps(obj).encode())
  with patch.object(urllib.request,'urlopen',provider),patch.object(kit,'log',logs.append),rt.installed(kit):
   model=kit.Model({'llm':{'base':'market'}},'https://fixture.invalid',{'tokens':{'shop':'SYNTHETIC-SECRET'}})
   with self.assertRaisesRegex(ValueError,'model_output_truncated'):model.complete([])
   self.assertIn('sleep',model.complete([]))
  self.assertEqual([b['max_tokens'] for b in bodies],[4000,8000])
  self.assertTrue(any('finish=length' in x for x in logs))
  self.assertFalse(any('SECRET' in x for x in logs))
if __name__=='__main__':unittest.main()
