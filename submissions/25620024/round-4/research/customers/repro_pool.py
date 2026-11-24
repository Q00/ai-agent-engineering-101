# Mirrors Q00/agent-market deploy/persona-pool.py (N=500, seed=7) but reads the parquet files remotely from HF.
import json, random, sys
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem
KEEP = ("uuid", "persona", "professional_persona", "family_persona", "culinary_persona", "hobbies_and_interests",
        "cultural_background", "sex", "age", "marital_status", "family_type", "housing_type", "occupation",
        "district", "province")
fs = HfFileSystem()
names = sorted(f"datasets/nvidia/Nemotron-Personas-Korea/data/train-{i:05d}-of-00009.parquet" for i in range(9))
n, rnd = 500, random.Random(7)
handles, picked = {}, []
while len(picked) < n:
    name = rnd.choice(names)
    if name not in handles:
        handles[name] = pq.ParquetFile(fs.open(name, "rb", block_size=8 * 2**20))
    f = handles[name]
    rg = rnd.randrange(f.num_row_groups)
    rows = f.read_row_group(rg, columns=list(KEEP)).to_pylist()
    rnd.shuffle(rows)
    picked += [r for r in rows[:max(1, n // 20)] if r.get("age", 0) >= 19]
    print(f"{name[-30:]} rg{rg}/{f.num_row_groups} -> {len(picked)}", flush=True)
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    for r in picked[:n]:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
print("done", min(n, len(picked)))
