from logic import digest, timestamp

def test(run,kit):
    assert timestamp({'timestamp':'0x20'})==32
    assert digest('invalid') is None
