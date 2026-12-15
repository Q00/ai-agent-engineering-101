def test(run,kit):
 from logic import patch,verify
 s="import re as _failure_re\n_FAILURE=_failure_re.compile(r'결제가 안 됐|서명 검증이 실패')\ndef _checkout_failure(args):\n q=args['text']\n if _FAILURE.search(q) and not _failure_re.search(r'환불\\s*요청',q):\n  if _failure_re.search(r'(?:면|다면)',q):return None\n  return {'state':'input_required','reply':'다시 송금하지 마세요'}\n return None\n"
 n=patch(s);assert patch(n)==n and verify(n)==8
