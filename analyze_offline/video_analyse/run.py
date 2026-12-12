import argparse
import glob
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
import extract

def find_vtt(subs_dir, vid):
    for name in (vid + ".en.vtt", vid + ".whisper.vtt", vid + ".en-orig.vtt"):
        p = os.path.join(subs_dir, name)
        if os.path.exists(p):
            return p, name[len(vid) + 1:-4]
    hits = sorted(glob.glob(os.path.join(subs_dir, vid + ".*.vtt")))
    for p in hits:
        tag = os.path.basename(p)[len(vid) + 1:-4]
        if tag.split("-")[0] in ("en", "en-orig"):
            return p, tag
    if hits:
        tag = os.path.basename(hits[0])[len(vid) + 1:-4]
        return hits[0], tag
    return None, None

def load_videos():
    d = json.load(open(config.VIDEOS_JSON))
    vids = d.get("videos", d) if isinstance(d, dict) else d
    by_id = {}
    for v in vids:
        vid = v.get("video_id")
        if not vid:
            continue
        p, tag = find_vtt(config.SUBS_DIR, vid)
        if not p:
            continue
        v = dict(v)
        v["_vtt"] = p
        v["_sub"] = tag
        by_id[vid] = v
    return by_id

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=0, help="只跑前 N 条")
    ap.add_argument("-v", "--video", action="append", default=[], help="指定 video_id，可重复")
    ap.add_argument("--force", action="store_true", help="已有结果也重跑")
    ap.add_argument("-w", "--workers", type=int, default=config.CONCURRENCY)
    a = ap.parse_args()

    os.makedirs(config.OUT_DIR, exist_ok=True)
    videos = load_videos()

    todo = []
    for vid, v in videos.items():
        if a.video and vid not in a.video:
            continue
        out = os.path.join(config.OUT_DIR, vid + ".json")
        if os.path.exists(out) and not a.force:
            continue
        todo.append((vid, v))
    todo.sort(key=lambda x: -(x[1].get("duration") or 0))
    if a.n:
        todo = todo[:a.n]

    if not todo:
        print("没有待处理视频")
        return

    print("待处理 %d 条，并发 %d" % (len(todo), a.workers))
    t0 = time.time()
    ok = fail = 0

    def work(item):
        vid, v = item
        print("-> %s %s (%.0f 分钟) [字幕:%s]" % (vid, (v.get("title") or "")[:50],
                                                 (v.get("duration") or 0) / 60, v.get("_sub")))
        r = extract.analyse(v, v["_vtt"])
        p = extract.save(r)
        return vid, r.get("opinion_count", 0), p

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(work, it) for it in todo]
        for f in as_completed(futs):
            try:
                vid, n, p = f.result()
                ok += 1
                print("   ✓ %s %d 个观点 -> %s" % (vid, n, os.path.basename(p)))
            except Exception as e:
                fail += 1
                print("   ✗ 失败: %s" % e)

    print("\n完成 %d 条，失败 %d 条，用时 %.1f 分钟" % (ok, fail, (time.time() - t0) / 60))

if __name__ == "__main__":
    sys.exit(main())
