def test(run, kit):
    result = run({}, kit)
    assert result == {'exclusive_lock': True, 'atomic_save': True, 'lock_released': True}
    return result
