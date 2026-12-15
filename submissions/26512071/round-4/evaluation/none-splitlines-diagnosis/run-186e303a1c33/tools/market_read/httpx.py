class Response:
    status_code = 200
    headers = {'content-type':'text/plain; charset=utf-8'}
    text = '\uc7ac\uace0 \ud655\uc778'
class Client:
    def __init__(self, *args, **kwargs): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def get(self, *args, **kwargs): return Response()
