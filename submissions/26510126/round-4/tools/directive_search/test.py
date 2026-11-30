from pathlib import Path
def test(run,kit):
 Path('test_directive_search.jsonl').write_text('S-40 test\n')
 assert run({'term':'S-40'},kit)['matches'][0]['text']=='S-40 test'
