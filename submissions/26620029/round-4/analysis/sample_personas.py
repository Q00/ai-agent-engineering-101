"""Sample Nemotron-Personas-Korea (NVIDIA, CC BY 4.0) through the Hugging Face datasets-server and keep the
structured fields plus the culinary and family persona text, for counting only.

usage: python3 sample_personas.py OUT.jsonl N_PAGES   (100 rows per page, pages spread over the 1,000,000 rows)
"""
import json
import random
import sys
import time
import urllib.request

API = "https://datasets-server.huggingface.co/rows?dataset=nvidia/Nemotron-Personas-Korea&config=default&split=train"
KEEP = ("sex", "age", "marital_status", "family_type", "housing_type", "occupation", "province", "district",
        "culinary_persona", "family_persona", "hobbies_and_interests_list")


def main():
    out, pages = sys.argv[1], int(sys.argv[2])
    random.seed(4)
    offsets = sorted(random.sample(range(0, 1_000_000 - 100, 100), pages))
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        for off in offsets:
            for i in range(4):
                try:
                    with urllib.request.urlopen(f"{API}&offset={off}&length=100", timeout=60) as r:
                        rows = json.load(r)["rows"]
                    break
                except Exception as e:
                    print("retry", off, type(e).__name__, file=sys.stderr)
                    time.sleep(5 * (i + 1))
            else:
                continue
            for r in rows:
                row = r["row"]
                f.write(json.dumps({k: row.get(k) for k in KEEP}, ensure_ascii=False) + "\n")
                n += 1
            time.sleep(0.5)
    print("rows", n)


if __name__ == "__main__":
    main()
