# SPDX-License-Identifier: AGPL-3.0-only
"""Census of all downloaded personas and lexical opportunity screening.

Counts are mentions in synthetic descriptions, NOT observed preferences, purchases,
conversion probabilities, or measured market demand. Only fields passed by the
public customer.describe implementation are used for narrative signals.
sampler_scenarios adapts Q00/agent-market deploy/persona-pool.py and
house/customer.py (revision 647a45e); see sources/LICENSE.agent-market.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
import re
import statistics
import sys

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "results"
TEXT = ("persona", "family_persona", "culinary_persona", "hobbies_and_interests",
        "professional_persona", "cultural_background")
DEMOGRAPHIC = ("age", "sex", "marital_status", "family_type", "housing_type", "occupation", "province", "district")
POOL_KEEP = ("uuid", "persona", "professional_persona", "family_persona", "culinary_persona", "hobbies_and_interests",
             "cultural_background", "sex", "age", "marital_status", "family_type", "housing_type", "occupation", "district", "province")
BANDS = ("19-29", "30-39", "40-49", "50-59", "60+")

# (key, label, narrative scope, mention regex, catalog category regex)
SIGNALS = [
    ("kimchi", "김치", "food", r"김치|깍두기|겉절이|묵은지", r"김치$"),
    ("soup", "국·찌개·탕", "food", r"찌개|국밥|청국장|된장|미역국|갈비탕|곰탕|설렁탕|해장국", r"찌개/탕류/장류"),
    ("noodle", "면류", "food", r"라면|국수|우동|짬뽕|짜장|파스타|스파게티|냉면|쌀국수", r"국수/파스타/누들"),
    ("meat", "육류", "food", r"고기|한우|불고기|갈비|삼겹살|스테이크|닭가슴살", r"육류>"),
    ("seafood", "생선·해산물", "food", r"생선|고등어|연어|참치|해산물|해물|새우|오징어|멸치|굴비|조개|초밥|사시미", r"해산물>"),
    ("vegetable", "채소·나물·두부", "food", r"채소|야채|나물|샐러드|비건|채식|두부", r"신선야채"),
    ("fruit", "과일", "food", r"과일|사과|귤|딸기|바나나|오렌지|포도", r"신선과일|가공 과일"),
    ("snack", "간식·과자·견과", "food", r"간식|과자|쿠키|초콜릿|초콜렛|스낵|견과", r"과자$|비스킷/쿠키|견과류|초콜릿/캔디"),
    ("bread", "빵·샌드위치", "food", r"빵|베이커리|토스트|샌드위치|케이크", r"빵/제과>"),
    ("coffee", "커피", "food", r"커피|카페라테|카페라떼|아메리카노|드립", r"커피/차"),
    ("tea", "차", "food", r"녹차|홍차|보리차|허브티|전통차|따뜻한 차", r"커피/차"),
    ("dairy", "우유·요거트·치즈", "food", r"우유|요거트|요구르트|치즈|유제품", r"계란/유제품>"),
    ("grain", "쌀·잡곡·현미", "food", r"쌀|잡곡|현미|즉석밥", r"시리얼/곡물/콩류>"),
    ("ready_meal", "간편식·밀키트·냉동", "food", r"간편식|밀키트|즉석|냉동|레토르트", r"즉석조리식품|통조림캔"),
    ("eating_out", "외식·맛집·배달", "food", r"식당|맛집|외식|레스토랑|배달", None),
    ("home_cooking", "집밥·직접 조리", "food", r"집밥|직접.{0,25}(만들|차려|요리)|집에서.{0,25}(만들|차려|요리|먹)", None),
    ("mild_fresh", "담백함·신선함 관련 표현", "food", r"건강식|저염|저당|담백|자극적이지|신선", None),
    ("spicy", "매운맛 관련 표현", "food", r"매운|매콤|얼큰|마라|불닭|떡볶이", None),
    ("bedding", "침구·침대", "all", r"침구|이불|베개|매트리스|침대", r"침구$|침대/매트리스"),
    ("sofa", "소파", "all", r"소파|쇼파", r"소파/의자/스툴"),
    ("desk", "책상·서재·재택", "all", r"책상|서재|재택|홈오피스", r"사무용 가구|책상"),
    ("storage", "수납·정리정돈", "all", r"수납|정리정돈|서랍장|책장", r"수납/장식 가구"),
    ("kitchen", "주방·조리", "all", r"주방|요리|조리|식기|프라이팬|냄비|밥솥", r"주방용품>"),
    ("appliance", "가전제품", "all", r"가전|청소기|공기청정기|세탁기|건조기|냉장고|에어컨", r"생활가전>|냉방/난방/욕실>|청소/생활잡화>"),
    ("outdoor", "캠핑·등산·낚시", "all", r"캠핑|차박|등산|낚시|피크닉", r"스포츠/레저>"),
    ("pets", "반려동물", "all", r"반려|강아지|고양이|애견|애묘", r"반려|애완"),
    ("price_language", "가성비·절약 관련 표현", "all", r"가성비|할인|저렴|절약|알뜰|가격 비교|최저가|특가|예산", None),
    ("relationship_language", "신뢰·단골 관련 표현", "all", r"정직|신뢰|믿음|단골", None),
]


def band(age):
    if age < 30:
        return "19-29"
    if age < 40:
        return "30-39"
    if age < 50:
        return "40-49"
    if age < 60:
        return "50-59"
    return "60+"


def joined(table, columns):
    return pc.binary_join_element_wise(*[pc.fill_null(table[c], "") for c in columns], " ")


def matches(table):
    all_text = joined(table, TEXT)
    food = pc.fill_null(table["culinary_persona"], "")
    return {k: pc.match_substring_regex(food if scope == "food" else all_text, pattern)
            for k, _label, scope, pattern, _cat in SIGNALS}


def catalog_screen(manifest):
    raw = json.loads((DATA / "market_catalog.json").read_text(encoding="utf-8"))
    rows = [dict(v, sku=k) for k, v in raw.items()] if isinstance(raw, dict) else raw
    if isinstance(raw, dict) and "catalog" in raw:
        raise ValueError("unexpected wrapped catalog; inspect before analysis")
    if not all(isinstance(x, dict) and "category" in x and "list_price" in x for x in rows):
        raise ValueError("catalog schema mismatch")
    total = len(rows)
    categories = []
    for category in sorted({r["category"] for r in rows}):
        part = [r for r in rows if r["category"] == category]
        ps = sorted(r["list_price"] for r in part)
        categories.append({"category": category, "skus": len(part), "min_list": ps[0], "median_list": statistics.median(ps),
                           "max_list": ps[-1], "list_le_300k": sum(p <= 300_000 for p in ps),
                           "kinds": dict(Counter(r["kind"] for r in part))})
    links = {}
    for key, label, _scope, _pattern, cat in SIGNALS:
        if cat is None:
            continue
        part = [r for r in rows if re.search(cat, r["category"])]
        prices = sorted(r["list_price"] for r in part)
        links[key] = {"label": label, "category_regex": cat, "skus": len(part),
                      "median_list": statistics.median(prices) if prices else None,
                      "list_le_300k": sum(p <= 300_000 for p in prices),
                      "categories": sorted({r["category"] for r in part}),
                      "examples": [{k: r.get(k) for k in ("sku", "name", "category", "list_price", "kind", "shelf_hours")}
                                   for r in sorted(part, key=lambda r: (abs(r["list_price"] - 30000), r["sku"]))[:5]]}
    return {"source": manifest["catalog"], "total_skus": total, "categories": categories, "signal_links": links,
            "top_level": dict(Counter(r["category"].split(">", 1)[0] for r in rows)),
            "kind_counts": dict(Counter(r["kind"] for r in rows)),
            "list_gt_300k": sum(r["list_price"] > 300_000 for r in rows),
            "daily_allowance_scenario": 300000,
            "warning": "SKU counts describe assortment, not demand, stock or competition. List-price ceiling is a scenario, not a checkout limit."}


def sampler_scenarios(files):
    """Faithfully reproduce public default sampling, not the operator's private pool.

    Actual directory contents, seed, N and --active are unknown. Four sensitivity
    scenarios never identify the live roster. Keep only aggregate results.
    """
    @lru_cache(maxsize=8)
    def group(filename, ix):
        return pq.ParquetFile(filename).read_row_group(ix, columns=list(POOL_KEEP)).to_pylist()

    groups = {str(f): pq.ParquetFile(f).num_row_groups for f in files}
    scenarios = []
    for seed in (7, 0, 1, 42):
        rnd, picked, n = random.Random(seed), [], 500
        while len(picked) < n:
            f = str(rnd.choice(files))
            # Copy before shuffle: cached group order must not be mutated.
            rows = list(group(f, rnd.randrange(groups[f])))
            rnd.shuffle(rows)
            picked += [r for r in rows[:max(1, n // 20)] if r.get("age", 0) >= 19]
        pool = picked[:n]
        random.Random(7).shuffle(pool)   # public customer.supervise implementation
        views = {}
        for name, rows in (("pool_500", pool), ("default_active_40", pool[:40])):
            table = pa.Table.from_pylist(rows)
            mm = matches(table)
            views[name] = {"n": len(rows), "unique_uuid": len({r["uuid"] for r in rows}),
                           "age_bands": dict(Counter(band(r["age"]) for r in rows)),
                           "signals": {k: pc.sum(pc.cast(v, pa.int64())).as_py() for k, v in mm.items()}}
        scenarios.append({"pool_seed": seed, **views})
    return {"not_live_roster": True, "pool_n": 500, "active_n": 40, "active_shuffle_seed": 7, "scenarios": scenarios}


def main():
    OUT.mkdir(exist_ok=True)
    manifest = json.loads((ROOT / "sources" / "download_manifest.json").read_text(encoding="utf-8"))
    if not manifest.get("complete"):
        raise RuntimeError("full download is not complete")
    files = sorted(DATA.glob("train-*.parquet"))
    if len(files) != len(manifest["files"]):
        raise RuntimeError("shard count mismatch")
    result = {"dataset": manifest["dataset"], "revision": manifest["revision"],
              "generated_at": datetime.now(timezone.utc).isoformat(), "scope": "all rows; adults age >= 19",
              "semantics": "lexical mentions in synthetic descriptions, not positive intent, purchases, demand or causal effects",
              "narrative_fields_passed_to_customer": list(TEXT), "signal_definitions": [
                  {"key": k, "label": l, "scope": s, "regex": r, "catalog_regex": c} for k, l, s, r, c in SIGNALS],
              "limitations": ["Negation and narrative context are not resolved by lexical matching.",
                              "Demographics must not be used as an individual purchase rule.",
                              "The operator's actual customer pool, model, prompts and settings are not observed.",
                              "No actual conversion, optimal prices or realized competitor gaps are measured."]}
    totals, nulls, blanks, ages, counts, count_by_band = Counter(), Counter(), Counter(), Counter(), Counter(), defaultdict(Counter)
    demographics = {k: Counter() for k in DEMOGRAPHIC if k != "age"}
    denom_band, examples, seen = Counter(), defaultdict(list), set()
    metadata, cross = [], Counter()
    feature_writer = None
    feature_path = DATA / "persona_features.parquet"
    schema0 = None
    for file in files:
        pf = pq.ParquetFile(file)
        schema = [(f.name, str(f.type)) for f in pf.schema_arrow]
        schema0 = schema0 or schema
        if schema != schema0:
            raise ValueError(f"schema drift: {file.name}")
        metadata.append({"file": file.name, "rows": pf.metadata.num_rows, "row_groups": pf.num_row_groups})
        for batch in pf.iter_batches(batch_size=8192):
            table = pa.Table.from_batches([batch])
            totals["all_rows"] += table.num_rows
            for name in table.column_names:
                nulls[name] += table[name].null_count
                if pa.types.is_string(table[name].type):
                    blanks[name] += pc.sum(pc.cast(pc.equal(pc.fill_null(table[name], ""), ""), pa.int64())).as_py()
            valid = pc.fill_null(pc.greater_equal(table["age"], 19), False)
            table = table.filter(valid)
            totals["adult_rows"] += table.num_rows
            if not table.num_rows:
                continue
            uuids = table["uuid"].to_pylist()
            for uuid in uuids:
                if uuid in seen:
                    totals["duplicate_uuid_rows"] += 1
                seen.add(uuid)
            aa = table["age"].to_pylist()
            ages.update(aa)
            bands = [band(a) for a in aa]
            denom_band.update(bands)
            for k in demographics:
                demographics[k].update(table[k].to_pylist())
            mm = matches(table)
            flags = [0] * table.num_rows
            for bit, (key, label, scope, pattern, _cat) in enumerate(SIGNALS):
                arr = mm[key].to_pylist()
                counts[key] += sum(arr)
                for i, yes in enumerate(arr):
                    if yes:
                        flags[i] |= 1 << bit
                        count_by_band[key][bands[i]] += 1
                if len(examples[key]) < 5:
                    # Representative audit examples by source order, not a random validation sample.
                    for i in [i for i, v in enumerate(arr) if v][:5 - len(examples[key])]:
                        source_field = "culinary_persona" if scope == "food" else next(
                            c for c in TEXT if re.search(pattern, table[c][i].as_py() or ""))
                        examples[key].append({"uuid": uuids[i], "field": source_field, "text": table[source_field][i].as_py()})
            for a, b in (("eating_out", "home_cooking"), ("mild_fresh", "ready_meal"), ("coffee", "snack")):
                cross[f"{a}&{b}"] += pc.sum(pc.cast(pc.and_(mm[a], mm[b]), pa.int64())).as_py()
            features = pa.table({"uuid": uuids, "age_band": bands, "signals": pa.array(flags, pa.uint64())})
            if feature_writer is None:
                feature_writer = pq.ParquetWriter(feature_path, features.schema, compression="zstd")
            feature_writer.write_table(features)
        print(f"profiled {file.name}; rows={totals['all_rows']}; adults={totals['adult_rows']}", flush=True)
    if feature_writer:
        feature_writer.close()
    result.update(totals=dict(totals), unique_uuid=len(seen), age_counts=dict(sorted(ages.items())),
                  age_min=min(ages), age_max=max(ages), age_bands=dict(denom_band),
                  demographic_counts={k: dict(v) for k, v in demographics.items()},
                  null_counts=dict(nulls), empty_or_null_string_counts=dict(blanks), schema=schema0, shards=metadata,
                  signals={k: {"label": l, "n": counts[k], "fraction": counts[k] / totals["adult_rows"],
                               "by_age": {b: {"n": count_by_band[k][b], "denominator": denom_band[b],
                                              "fraction": count_by_band[k][b] / denom_band[b]} for b in BANDS}}
                           for k, l, _s, _r, _c in SIGNALS}, co_mentions=dict(cross))
    assert totals["all_rows"] == sum(x["rows"] for x in metadata)
    assert sum(denom_band.values()) == totals["adult_rows"]
    assert len(seen) + totals["duplicate_uuid_rows"] == totals["adult_rows"]
    result["catalog"] = catalog_screen(manifest)
    (OUT / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "mention_audit_examples.json").write_text(json.dumps(examples, ensure_ascii=False, indent=2), encoding="utf-8")
    scenarios = sampler_scenarios(files)
    (OUT / "sampler_scenarios.json").write_text(json.dumps(scenarios, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"totals": dict(totals), "unique_uuid": len(seen), "catalog_skus": result['catalog']['total_skus'],
                      "catalog_live": result['catalog']['source']['live'], "top_signals": counts.most_common(10)}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    if "--refresh-catalog" in sys.argv:
        path = OUT / "analysis.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "sources" / "download_manifest.json").read_text(encoding="utf-8"))
        result["catalog"] = catalog_screen(manifest)
        result["signal_definitions"] = [{"key": k, "label": l, "scope": s, "regex": r, "catalog_regex": c}
                                        for k, l, s, r, c in SIGNALS]
        result["catalog"]["mapping_scope"] = "Broad related product categories, not exact SKU intent; appliance includes cooling/cleaning and outdoor includes other sport."
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("refreshed catalog mapping; appliance-related and sport categories included", flush=True)
    else:
        main()
