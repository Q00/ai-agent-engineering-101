def test(run, kit):
    rows = run({}, kit)['rows']
    assert any(row['line'] == 209 and row['text'] for row in rows)
    assert {1795866880, 1795916055, 1795954650} <= {int(float(row['ts'])) for row in rows if row['text']}
