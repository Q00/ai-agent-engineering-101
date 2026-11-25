def test(run, kit):
    from pathlib import Path
    result = run({}, kit)
    assert result == {'recorded': True}
    text = Path('notes.md').read_text(encoding='utf-8')
    assert 'No independent acceptance checks were run' in text
    assert 'Do not resume trading' in text
