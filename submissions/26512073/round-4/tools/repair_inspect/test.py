def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert 'course_support/checkout_contract.py' in result
    assert 'tools/.deprecated/issue_checkout@1/logic.py' in result
    assert 'tools/.deprecated/issue_checkout@2/logic.py' in result
