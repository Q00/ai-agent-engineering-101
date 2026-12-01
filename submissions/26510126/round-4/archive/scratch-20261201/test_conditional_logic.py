    if re.search(r'조건\s*맞으면|조건이\s*맞으면|괜찮으면', text):
        return completed(message + ' 조건을 확인하신 뒤 상품과 구매 의사를 명확히 알려 주세요.' + unchecked)
    if re.search(r'사이즈|치수|', text):
        pass
