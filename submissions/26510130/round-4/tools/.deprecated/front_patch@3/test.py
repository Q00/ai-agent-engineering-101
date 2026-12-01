def test(run,kit):
 try: run({'file':'decision_model.md'},kit)
 except FileNotFoundError: pass
