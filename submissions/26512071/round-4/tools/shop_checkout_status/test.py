import hashlib

def test(run, kit):
    out = run({}, kit)
    assert out["ok"] is True
    assert out["state"] == "testing_wrapper_ready"
    assert out["pinned_sha"] == "f4290957411671dce89eac55b1e3c8b2f4bb687d327b9d8021ae580a639d37ff"
