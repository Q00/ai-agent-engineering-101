"""Full-column contextual checks and catalog-name screening; no model calls.

Mention counts remain lexical, including negation. A second Python regex scan of
a deterministic sample independently checks the Arrow implementation.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import re

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA, OUT = ROOT / "data", ROOT / "results"

# key: (persona mention, catalog product-name search); None means context only.
RULES = {
    "korean_food": (r"한식|집밥|비빔밥|청국장", None),
    "japanese_food": (r"일식|사케동|가츠동|가이세키|초밥|사시미", None),
    "chinese_food": (r"중식|짜장|짬뽕|탕수육|마라", None),
    "western_food": (r"양식|파스타|스테이크|피자|리조또", None),
    "pizza": (r"피자", r"피자"),
    "burger": (r"햄버거|버거", r"햄버거|버거"),
    "chicken": (r"치킨", r"치킨|닭강정"),
    "donkatsu": (r"돈가스|돈까스|돈카츠", r"돈가스|돈까스|돈카츠"),
    "bibimbap": (r"비빔밥", r"비빔밥"),
    "cheonggukjang": (r"청국장", r"청국장"),
    "tteokbokki": (r"떡볶이", r"떡볶이"),
    "salad": (r"샐러드", r"샐러드"),
    "kimchi": (r"김치|깍두기|겉절이|묵은지", r"김치|깍두기|겉절이|묵은지"),
    "soup": (r"찌개|국밥|청국장|된장|미역국|갈비탕|곰탕|설렁탕|해장국", r"찌개|국밥|청국장|된장|미역국|갈비탕|곰탕|설렁탕|해장국"),
    "meat": (r"고기|한우|불고기|갈비|삼겹살|스테이크|닭가슴살", r"한우|불고기|갈비|삼겹살|스테이크|닭가슴살"),
    "meat_avoid_context": (r"고기보다는|고기를 뺀|고기가 들어가지|고기를 피|고기를 먹지|고기보다.{0,15}(나물|생선|채소)|고기 없는", None),
    "delivery_avoid_context": (r"배달.{0,15}(않|제한|보다|거의|드물)|배달 음식은.{0,20}(한 달|한달|보름|2주)", None),
    "price_terms_food_only": (r"가성비|할인|저렴|절약|알뜰|가격 비교|최저가|특가|예산", None),
    "chain_restaurant": (r"도미노|맘스터치|롯데리아|맥도날드|버거킹|서브웨이|써브웨이|교촌|굽네|BBQ|스타벅스", None),
}


def main():
    count, by_age, n, examples = Counter(), defaultdict(Counter), 0, defaultdict(list)
    sample, independent = [], Counter()
    for file in sorted(DATA.glob("train-*.parquet")):
        pf = pq.ParquetFile(file)
        for batch_index, batch in enumerate(pf.iter_batches(batch_size=8192, columns=["uuid", "age", "culinary_persona"])):
            table = pa.Table.from_batches([batch])
            table = table.filter(pc.greater_equal(table["age"], 19))
            n += table.num_rows
            text = table["culinary_persona"]
            ages = table["age"].to_pylist()
            for key, (pattern, _) in RULES.items():
                mask = pc.match_substring_regex(text, pattern).to_pylist()
                count[key] += sum(mask)
                for i, yes in enumerate(mask):
                    if yes:
                        by_age[key]["19-39" if ages[i] < 40 else "40-59" if ages[i] < 60 else "60+"] += 1
                if len(examples[key]) < 3:
                    for i in [i for i, yes in enumerate(mask) if yes][:3-len(examples[key])]:
                        examples[key].append({"uuid": table["uuid"][i].as_py(), "text": text[i].as_py()})
            # One source-position sample per batch; independent Python implementation.
            i = random.Random(f"{file.name}:{batch_index}").randrange(table.num_rows)
            row = table.slice(i, 1).to_pylist()[0]
            sample.append(row)
    for row in sample:
        for key, (pattern, _) in RULES.items():
            independent[key] += bool(re.search(pattern, row["culinary_persona"]))
    arrow = {k: pc.sum(pc.cast(pc.match_substring_regex(pa.array([r["culinary_persona"] for r in sample]), p), pa.int64())).as_py()
             for k, (p, _) in RULES.items()}
    assert all(arrow[k] == independent[k] for k in RULES)
    old = json.loads((OUT / "analysis.json").read_text(encoding="utf-8"))
    for key in ("kimchi", "soup", "meat"):
        assert old["signals"][key]["n"] == count[key]
    assert n == old["totals"]["adult_rows"]
    raw = json.loads((DATA / "market_catalog.json").read_text(encoding="utf-8"))
    catalog = [dict(v, sku=k) for k, v in raw.items()] if isinstance(raw, dict) else raw
    catalog_match = {}
    for key, (_, product_pattern) in RULES.items():
        if product_pattern is None:
            continue
        rows = [r for r in catalog if r.get("kind") == "food" and re.search(product_pattern, r["name"])]
        catalog_match[key] = {"name_regex": product_pattern, "food_skus": len(rows),
                              "examples": [{k: r[k] for k in ("sku", "name", "category", "list_price")} for r in rows[:5]]}
    result = {"n": n, "semantics": "Mentions, including negative and restaurant context. Product-name matches are conservative lexical links, not a complete semantic catalog.",
              "counts": dict(count), "by_age": {k: dict(v) for k,v in by_age.items()},
              "rules": {k: {"persona_regex": p, "product_regex": c} for k, (p,c) in RULES.items()},
              "food_catalog_matches": catalog_match, "audit_examples": dict(examples),
              "checks": {"sample_n": len(sample), "independent_python_regex_equals_arrow": True,
                         "full_count_reconciles_with_first_pass": ["kimchi", "soup", "meat"], "adult_denominator_reconciles": True}}
    (OUT / "food_fit_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"n": n, "counts": dict(count), "catalog_food_skus": {k:v['food_skus'] for k,v in catalog_match.items()},
                      "checks": result['checks']}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
