def test(run, kit):
    # Test invalid events (not list)
    try:
        run({'events': {}}, kit)
        assert False, 'Should raise ValueError on non-list events'
    except ValueError:
        pass

    # Test invalid event item (not dict)
    try:
        run({'events': [123]}, kit)
        assert False, 'Should raise ValueError if event not dict'
    except ValueError:
        pass

    # Test merge and sorting
    state1 = run({'events': [{'id':'1','status':'QUOTED','observed_time':10,'shop':'a','SKU':'x','reason':'r','checkout_hash':'h'}]}, kit)
    state2 = run({'events': [{'id':'2','status':'SETTLED','observed_time':20,'shop':'a','SKU':'x','reason':'r','checkout_hash':'h'}, {'id':'3','status':'REFUSED','observed_time':15}]}, kit)

    # Check events sorted
    times = [ev['observed_time'] for ev in state2['events']]
    assert times == sorted(times), 'Events must be sorted by observed_time'

    # Paid_count counts only settled with binding keys
    assert state2['paid_count'] == 1, f'paid_count should be 1 but got {state2["paid_count"]}'

    # Final status should not regress from SETTLED
    assert state2['final_status'] == 'SETTLED', f'final_status should be SETTLED but got {state2["final_status"]}'

    return True
