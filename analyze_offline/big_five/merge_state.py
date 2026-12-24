import json
import os
from collections import Counter, defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "output")
APEC = os.path.join(OUT_DIR, "trump_apec_state.jsonl")
ALL = os.path.join(OUT_DIR, "trump_all_state.jsonl")
MERGED = os.path.join(OUT_DIR, "trump_state_merged.jsonl")
SUMMARY = os.path.join(OUT_DIR, "trump_state_summary.json")

DIMS = ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]


def load(p):
    return [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]


def key(r):
    return (r["video_id"], r.get("topic", ""), r.get("quote", ""))


records = []
seen = set()
source_count = {"apec": 0, "all": 0, "dup": 0}
for path, src in [(APEC, "apec"), (ALL, "all")]:
    for r in load(path):
        k = key(r)
        if k in seen:
            source_count["dup"] += 1
            continue
        seen.add(k)
        r["_source"] = src
        records.append(r)
        source_count[src] += 1

records.sort(key=lambda r: (r["video_id"], r.get("topic", "")))
with open(MERGED, "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

videos = sorted({r["video_id"] for r in records})
dim_dist = {}
for d in DIMS:
    c = Counter(r["dimensions"][d]["level"] for r in records)
    dim_dist[d] = {"high": c["high"], "low": c["low"], "uncertain": c["uncertain"]}

per_video = defaultdict(lambda: Counter())
for r in records:
    per_video[r["video_id"]]["clips"] += 1
    for d in DIMS:
        per_video[r["video_id"]][d] += 1

summary = {
    "speaker": "Donald Trump",
    "total_clips": len(records),
    "total_videos": len(videos),
    "source": source_count,
    "dimension_distribution": dim_dist,
    "videos": [
        {"video_id": vid, "clips": per_video[vid]["clips"]}
        for vid in videos
    ],
}
with open(SUMMARY, "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

print("merged clips:", len(records), "videos:", len(videos))
print("source:", source_count)
for d in DIMS:
    print(f"  {d}: {dim_dist[d]}")
print("->", MERGED)
print("->", SUMMARY)
