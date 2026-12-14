from datetime import datetime
from logic import EGG,may_issue,wanted

def test(run,kit):
    at=int(datetime.fromisoformat('2026-11-26T12:00:00+09:00').timestamp())
    c={'sku':EGG,'grade':'C','expires_at':at+48*3600}
    assert wanted('계란 지금 있나요?')
    assert not wanted('계란 말고 두부')
    assert not may_issue(c,'계란 지금 있나요?',[],at)
    assert may_issue(c,'C등급으로 결제서 주세요.',[],at)
    assert may_issue(c,'오늘 먹을 계란',[],at)
    assert may_issue(c,'내일 먹을 계란',[],at)
    assert not may_issue({**c,'expires_at':at+7*3600},'오늘 먹을 계란',[],at)
    assert not may_issue(c,'내일 먹을 계란',[{'them':'B등급 이상만 주세요'}],at)
    assert may_issue(c,'C등급으로 결제서 주세요.',[{'them':'B등급만 살게요'}],at)
    assert run({},kit)['egg_c_requires_opt_in_or_meal_horizon']
