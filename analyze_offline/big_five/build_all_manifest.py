import json
import glob
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
CRAWL = os.path.join(BASE, "..", "..", "video_crawl", "output", "donald_trump")
CLIP_DIR = os.path.join(BASE, "..", "video", "out_clips")
TYPICAL = os.path.join(BASE, "..", "video", "apec", "typical_clips_trump.json")
OUT_DIR = os.path.join(BASE, "output")
os.makedirs(OUT_DIR, exist_ok=True)

meta = json.load(open(os.path.join(CRAWL, "videos.json"), encoding="utf-8"))
meta_ids = {v["video_id"] for v in meta}

ap = json.load(open(TYPICAL, encoding="utf-8"))
ap_vids = {r["video_id"] for r in ap["trump"]}

OTHER_TITLE = re.compile(
    r"Putin Press Conference|Putin Humiliates|Putin Addresses|Putin Delivers|Putin Slams|"
    r"Vladimir Putin|Russian President Addresses|Carney|Sheinbaum|Takaichi|"
    r"Prabowo|Albanese|Anutin|Marape", re.I)

clips, dropped = [], []
zero = []
for f in sorted(glob.glob(os.path.join(CLIP_DIR, "*.json"))):
    vid = os.path.basename(f)[:-5]
    if vid not in meta_ids:
        continue
    c = json.load(open(f, encoding="utf-8"))
    title = c.get("title", "")
    if vid in ap_vids:
        dropped.append((vid, title[:55], "already APEC"))
        continue
    if OTHER_TITLE.search(title):
        dropped.append((vid, title[:55], "other leader"))
        continue
    raw = c.get("clips", [])
    if not raw:
        zero.append((vid, title[:55]))
        continue
    for clip in raw:
        lines = [x.get("text", "").strip() for x in clip.get("lines", []) if x.get("text", "").strip()]
        if len(lines) < 2:
            continue
        clips.append({
            "video_id": vid,
            "title": title,
            "date": c.get("date", ""),
            "channel": c.get("channel", ""),
            "webpage_url": c.get("webpage_url", ""),
            "topic": clip.get("topic", ""),
            "viewpoint": clip.get("viewpoint", ""),
            "quote": clip.get("viewpoint", ""),
            "lines": lines,
        })

vids = sorted({r["video_id"] for r in clips})
manifest = os.path.join(OUT_DIR, "trump_all_clips.json")
json.dump({"speaker": "Donald Trump", "video_count": len(vids), "clip_count": len(clips),
           "videos": vids, "clips": clips},
          open(manifest, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

print("TODO clips:", len(clips), "videos:", len(vids))
print("zero-clip:", len(zero))
for v, t in zero:
    print("  zero", v, "|", t)
print("dropped:", len(dropped))
for v, t, why in dropped:
    print(f"  drop {v:14s} [{why}] {t}")
