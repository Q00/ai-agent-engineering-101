from logic import emit, MARKET_GRADE_ONLY

def test(run,kit):
    assert callable(emit)
    assert MARKET_GRADE_ONLY.search('시장 인증서 원본에 등급이 필수입니다')
    assert not MARKET_GRADE_ONLY.search('현재 등급과 결제서 부탁합니다')

legacy_119b_test=test
from pathlib import Path
from logic import emit, hold_seconds, hold_value, MARKET_GRADE_ONLY

def test(run,kit):
    legacy_119b_test(run,kit)
    assert callable(emit)
    assert MARKET_GRADE_ONLY.search('시장 인증서 원본에 등급이 필수입니다')
    assert not MARKET_GRADE_ONLY.search('현재 등급과 결제서 부탁합니다')
    assert hold_value(b'{"seconds":240}')==240 and hold_value(b'{"seconds":180}')==180 and hold_value(b'{"seconds":600}')==600
    assert hold_value(b'{"seconds":119}')==600 and hold_value(b'{"seconds":601}')==600 and hold_value(b'{"seconds":"240"}')==600
    assert hold_value(b'{"seconds":true}')==600 and hold_value(b'{}')==600 and hold_value(b'[240]')==600 and hold_value(b'{bad')==600
    assert hold_seconds(Path('state/_test/no-such-folder'))==600
