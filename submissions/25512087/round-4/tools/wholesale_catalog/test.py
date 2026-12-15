def test(run,kit):
 if not kit.testing:
  assert isinstance(run({'query':'생수'},kit),list)
