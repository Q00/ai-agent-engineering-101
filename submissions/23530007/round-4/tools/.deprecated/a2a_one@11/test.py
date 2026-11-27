def test(run, kit):
    assert run({'_norm_test': '둥굴레차 있어요? G0746760c'}, kit)['text']
