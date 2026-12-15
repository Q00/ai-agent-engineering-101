def test(run, kit):
    assert 'playbook' in run({'file':'README.md'}, kit)['text']
    assert run({'file':'skus.json','key':'stock_first'}, kit)['fast']
    return 'ok'
