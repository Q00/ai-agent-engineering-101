"""Count which catalog food categories each household segment's culinary_persona text mentions.

usage: python3 persona_demand.py personas/sample.jsonl OUT.json
Segments: by family_type folded into 1인 / 부부 / 부부+자녀 / 부모동거 / 한부모 / 다세대, and by age band 20-39 / 40-59 / 60+.
The keyword lists are mine (catalog category -> words people use); they are a rough proxy, not ground truth.
"""
import collections
import json
import sys

KEYS = {
    "식품>김치/반찬/즉석요리": ["김치", "반찬", "밑반찬", "즉석", "간편식", "밀키트", "국", "찌개", "탕"],
    "식품>야채/과일": ["과일", "사과", "배", "귤", "딸기", "채소", "야채", "나물", "고추", "상추"],
    "식품>육류": ["고기", "삼겹", "소고기", "돼지", "닭", "갈비", "불고기"],
    "식품>해산물": ["생선", "회", "해산물", "굴비", "고등어", "새우", "오징어", "멸치", "전복"],
    "식품>시리얼/곡물/콩류": ["쌀", "잡곡", "현미", "콩", "밥", "시리얼", "오트"],
    "식품>음료": ["커피", "차", "음료", "주스", "막걸리", "맥주", "소주", "와인", "녹차"],
    "식품>빵/제과": ["빵", "케이크", "과자", "디저트", "떡"],
    "식품>계란/유제품": ["계란", "달걀", "우유", "치즈", "요거트"],
    "건강": ["건강", "영양", "보양", "홍삼", "저염", "다이어트", "단백질"],
    "배달/외식": ["배달", "외식", "식당", "맛집"],
}


def segment(r):
    f = r.get("family_type") or ""
    if f.startswith("혼자"):
        fam = "1인"
    elif f == "배우자와 거주":
        fam = "부부"
    elif f.startswith("배우자·자녀") or f.startswith("배우자, 자녀"):
        fam = "부부+자녀"
    elif "한부모" in f:
        fam = "한부모"
    elif "부모" in f or "어머니" in f or "아버지" in f:
        fam = "부모동거"
    else:
        fam = "다세대/기타"
    a = r.get("age") or 0
    band = "20-39" if a < 40 else "40-59" if a < 60 else "60+"
    return fam, band


def main():
    rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
    seg_n, hits = collections.Counter(), collections.defaultdict(collections.Counter)
    for r in rows:
        text = (r.get("culinary_persona") or "") + " " + (r.get("family_persona") or "")
        for s in segment(r):
            seg_n[s] += 1
            for cat, words in KEYS.items():
                if any(w in text for w in words):
                    hits[s][cat] += 1
    out = {"source": "Nemotron-Personas-Korea (NVIDIA, CC BY 4.0), 2,000-row sample over 20 pages of 100",
           "n": len(rows), "segments": {}}
    for s, n in seg_n.most_common():
        share = {c: round(k / n, 2) for c, k in hits[s].most_common()}
        out["segments"][s] = {"people": n, "share_of_sample": round(n / len(rows), 3), "mentions": share}
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for s, v in out["segments"].items():
        print(s, v["people"], list(v["mentions"].items())[:6])


if __name__ == "__main__":
    main()
