def f():
 terms=[q for q in positive if len(q)>=2 and re.search(r'(?<![가-힣A-Za-z0-9])'+re.escape(q)+r'(?![가-힣A-Za-z0-9])',name)]
