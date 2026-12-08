def test(run,kit):
 r=run({'text':'취나물 포장량이 몇 g인가요? 소포장인가요?'},kit)
 assert '확인할 수 없습니다' in r['reply'] and 'data' not in r
 r=run({'text':'G159be1f8 잎 상태를 알려주세요'},kit)
 assert '실제 상태' in r['reply'] and r['state']=='input_required'
