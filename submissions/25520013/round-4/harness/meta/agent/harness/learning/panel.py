from pathlib import Path
p=Path('view.py')
s=p.read_text().replace('        if "24h판매n="','''        if line.startswith("대기 0 vs 마지막 매입"):
            line=line.replace("대기 0 vs 마지막 매입 Δ원 하단/중앙","대기0 대비 마지막 매입 Δ원(24h외삽 하/중)").replace(" · "," ")
        if line.startswith("후속시≈") or "개추정" in line or "개견적" in line:
            line=line.replace("개추정","추").replace("개견적","견").replace("개+","+").replace("개-","-")
        if "24h판매n="''')
s=s.replace('extra.append(f"{sku[1]}/{match[1]} {pred}")','''line=re.sub(r"24h판매n=\\d+ 마감수요≈[\\d.]+/[\\d.]+",f"마감{pred}",line)''')
s=s.replace('.replace(" 보유"," ").replace(" 미충족"," 미충족")','.replace(" 보유"," ")')
s=s.replace('line=line.replace("개추정","추").replace("개견적","견")','line=line.replace("개추정","추정").replace("개견적","견적")')
s=s.replace('.replace("까지 현금 "," ")','.replace("까지 현금 "," 현금")')
p.write_text(s)
