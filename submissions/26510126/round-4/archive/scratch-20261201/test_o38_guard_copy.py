def f(t):
  unsafe=bool(re.search(r"(?:등급.{0,20}일치.{0,20}증명서|증명서.{0,30}(?:일치|맞)|안팎)|X",t,re.I))
