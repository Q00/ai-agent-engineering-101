from pathlib import Path
p=Path('view.py')
s=p.read_text().replace('        if "마감까지 예상 판매"', '''        if line.startswith("현금 "):
            line=line.replace("크레딧","").replace(" · "," ").replace("까지 현금 "," ").replace("다음 시각 ","다음 ").replace("열림까지 ","개장 ").replace("지금 열림","열림").replace("닫힘까지 ","종료 ")
        if line.startswith("단골 답장에 냉장고"):
            line="냉장고 별도 안내 가능(문의 답변 뒤 단골별 1회)"
        if line.startswith("품절 답장은 원래 문의"):
            line="품절은 먼저 답하고 타상품 희망자만 냉장고 별도 안내"
        if "마감까지 예상 판매"''')
s=s.replace('if "24h판매n="', 'if "24h판매n="')
s=s.replace('line=line.replace("24h판매n=","24h×").replace("마감수요≈","외삽").replace(" 보유"," ").replace(" 미충족"," 미응")','line=line.replace("24h판매n=","24h×").replace("마감수요≈","외삽").replace(" 보유"," ").replace(" 미충족"," 미충족")')
s=s.replace('if pair: extra.append("유사 "+" / ".join(pair))','if pair: extra.append("유사 "+" / ".join(pair))')
s=s.replace('for t,name,sku,held in cache.get("due",[])[:1]:','for t,name,sku,held in cache.get("due",[]):')
s=s.replace('if held else "품절"))','if held else "품절"))\n            break')
s=s.replace('f"보정 하/중','f"보정 하/중')
s=s.replace('f"{sku[1]}/{match[1]} 마감 {pred}"', 'f"{sku[1]}/{match[1]} {pred}"')
s=s.replace('if line.startswith("단골 이력 마지막 반영") and cache.get("due"):','if line.startswith("단골 이력 마지막 반영") and any(t>=now for t,*_ in cache.get("due",[])):')
s=s.replace("if cache.get", "if cache.get")
p.write_text(s)
