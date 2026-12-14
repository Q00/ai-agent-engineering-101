from logic import compact,refused_labels
def test(run,kit):
 assert compact('자반 고등어')=='자반고등어'
 assert refused_labels(['부추는 안 산다'])==['부추']
