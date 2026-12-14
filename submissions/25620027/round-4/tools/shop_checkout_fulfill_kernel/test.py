from logic import issue
import inspect

def test(run,kit):
    assert callable(issue)
    assert 'helpers' in inspect.signature(issue).parameters
