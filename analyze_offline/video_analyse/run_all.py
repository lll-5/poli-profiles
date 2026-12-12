import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
import extract
import subs

LOCK = threading.Lock()

def load_videos():
    d = json.load(open(config.VIDEOS_JSON))
    vids = d.get("videos", d) if isinstance(d, dict) else d
    by_id = {}
    for v in vids:
        vid = v.get("video_id")
        if vid and os.path.exists(os.path.join(config.SUBS_DIR, vid + ".en.vtt")):
            by_id[vid] = v
    return by_id

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=0, help="只跑前 N 条（按总块数升序）")
    ap.add_argument("-v", "--video", action="append", default=[], help="指定 video_id，可重复")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--empty-only", action="store_true",
                    help="只重跑已有结果里观点为空、且没有 brief 的条目")
    ap.add_argument("-w", "--workers", type=int, default=4, help="并发块数")
    a = ap.parse_args()

    os.makedirs(config.OUT_DIR, exist_ok=True)
    videos = load_videos()

    todo = {}
    for vid, v in videos.items():
        if a.video and vid not in a.video:
            continue
        out = os.path.join(config.OUT_DIR, vid + ".json")
        exists = os.path.exists(out)
        if a.empty_only:
            if not exists:
                continue
            try:
                d = json.load(open(out))
            except Exception:
                continue
            if d.get("opinion_count", 0) == 0 and not d.get("brief"):
                todo[vid] = v
            continue
        if exists and not a.force:
            continue
        todo[vid] = v

    if not todo:
        print("没有待处理视频")
        return

    print("切分 %d 条视频的字幕…" % len(todo))
    state, jobs = {}, []
    for vid, v in todo.items():
        try:
            slices = subs.build_slices(os.path.join(config.SUBS_DIR, vid + ".en.vtt"))
        except Exception as e:
            print("  %s 字幕解析失败: %s" % (vid, e))
            continue
        if not slices:
            print("  %s 无字幕内容，跳过" % vid)
            continue
        chunks = extract._chunks(slices)
        state[vid] = {"video": v, "slices": slices, "total": len(chunks),
                      "raw": {}, "briefs": {}, "done": 0, "failed": 0}
        for i, ch in enumerate(chunks, 1):
            jobs.append((vid, i, len(chunks), ch, v.get("title", "")))

    if not jobs:
        print("没有可跑的分块")
        return

    order = {vid: len(st["slices"]) for vid, st in state.items()}
    jobs.sort(key=lambda j: (order[j[0]], j[0], j[1]))
    total_jobs = len(jobs)
    print("共 %d 块 / %d 条视频，并发 %d\n" % (total_jobs, len(state), a.workers))

    t0 = time.time()
    step = max(1, total_jobs // 40)
    finished = 0
    saved = 0

    def work(job):
        vid, i, tot, ch, title = job
        ops, brief, err = extract.run_chunk(ch, title, i, tot)
        return vid, i, ops, brief, err

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(work, j): j for j in jobs}
        for f in as_completed(futs):
            vid, i, ops, brief, err = f.result()
            finished += 1
            with LOCK:
                st = state[vid]
                st["raw"][i] = ops
                st["briefs"][i] = brief
                st["done"] += 1
                if err:
                    st["failed"] += 1
                if st["done"] == st["total"]:
                    res = extract.finalize(st["video"], st["slices"],
                                           [o for k in sorted(st["raw"]) for o in st["raw"][k]],
                                           st["total"],
                                           [st["briefs"][k] for k in sorted(st["briefs"])])
                    p = extract.save(res)
                    saved += 1
                    mins = (st["video"].get("duration") or 0) / 60
                    bf = res.get("brief") or {}
                    tag = bf.get("speech_act", "-")
                    print("  ✓ [%2d/%2d] %s %5.1f分钟 分%2d块 失败%d → %d 观点 [%s]" %
                          (saved, len(state), vid, mins, st["total"], st["failed"],
                           res["opinion_count"], tag))
                    st["raw"] = {}
                    st["briefs"] = {}
            if finished % step == 0:
                el = time.time() - t0
                eta = el / finished * (total_jobs - finished) / 60
                print("    … 块 %d/%d  已出 %d 条  用时%.0f分 预计还要%.0f分" %
                      (finished, total_jobs, saved, el / 60, eta))

    print("\n完成 %d 条，共 %.1f 分钟，%d 块" % (saved, (time.time() - t0) / 60, total_jobs))

if __name__ == "__main__":
    sys.exit(main())
