import glob
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import frame as F

BASE = F.BASE
SRC = F.SRC
DST = F.DST
TMP = os.environ.get("FRAME_TMP", F.TMP)
MERGE_GAP = 90.0

def plan(ops):
    wins = []
    for o in ops:
        mid = (o["start"] + o["end"]) / 2.0
        wins.append({"mid": mid, "lo": max(0.0, mid - 2), "hi": mid + 2, "op": o})
    wins.sort(key=lambda x: x["lo"])
    groups = []
    for w in wins:
        if groups and w["lo"] - groups[-1]["hi"] <= MERGE_GAP:
            groups[-1]["hi"] = max(groups[-1]["hi"], w["hi"])
            groups[-1]["items"].append(w)
        else:
            groups.append({"lo": w["lo"], "hi": w["hi"], "items": [w]})
    return groups

def grab(url, lo, hi, mp4):
    os.makedirs(os.path.dirname(mp4), exist_ok=True)
    for p in (mp4,):
        if os.path.exists(p):
            os.remove(p)
    cmd = [F.YTDLP, "--proxy", F.PROXY, "--js-runtimes", "deno:" + (os.environ.get("DENO_BIN") or shutil.which("deno") or "deno"), "-f", "137/136/135/bv*[height<=1080]",
           "--download-sections", "*%s-%s" % (F.clock(lo), F.clock(hi)),
           "--no-part", "--no-warnings", "--socket-timeout", "20",
           "--retries", "3", "--fragment-retries", "3",
           "-o", mp4, url]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    ok = os.path.exists(mp4) and os.path.getsize(mp4) > 20000
    return ok, ("" if ok else (r.stderr or "")[-260:])

def shot(mp4, jpg, at):
    at = max(0.0, at)
    if os.path.exists(jpg):
        os.remove(jpg)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", "%.2f" % at, "-i", mp4,
           "-frames:v", "1", "-q:v", "2", jpg]
    try:
        subprocess.run(cmd, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return False
    return os.path.exists(jpg) and os.path.getsize(jpg) > 5000

def done(vid, n_ops):
    mp = os.path.join(DST, vid, "meta.json")
    if not os.path.exists(mp):
        return False
    try:
        m = json.load(open(mp))
    except Exception:
        return False
    items = m.get("items") or []
    return len(items) == n_ops and all(i.get("ok") for i in items)

def run_video(vid):
    d = json.load(open(os.path.join(SRC, vid + ".json")))
    ops = d.get("opinions") or []
    if not ops:
        return "empty", 0, 0
    url = d.get("webpage_url") or ("https://www.youtube.com/watch?v=" + vid)
    outdir = os.path.join(DST, vid)
    os.makedirs(outdir, exist_ok=True)
    groups = plan(ops)
    rows = {}
    t0 = time.time()
    print("  %d 个观点 → %d 个下载区间" % (len(ops), len(groups)), flush=True)

    for gi, g in enumerate(groups):
        span = g["hi"] - g["lo"]
        mp4 = os.path.join(TMP, "g%d.mp4" % gi)
        ok, err = grab(url, g["lo"], g["hi"], mp4)
        if not ok:
            time.sleep(3)
            ok, err = grab(url, g["lo"], g["hi"], mp4)
        print("  [g%d] %s-%s (%.0fs) %s" % (
            gi, F.clock(g["lo"]), F.clock(g["hi"]), span, "ok" if ok else "FAIL " + err.replace("\n", " ")[:90]),
            flush=True)
        for w in g["items"]:
            o = w["op"]
            jpg = os.path.join(outdir, "%02d.jpg" % o["id"])
            okf = bool(ok) and shot(mp4, jpg, w["mid"] - g["lo"])
            desc, dt, txt = {}, 0.0, {"backdrop": [], "caption": []}
            if okf:
                desc, dt = F.describe(jpg)
                try:
                    txt = F.ocr_of(jpg)
                except Exception as e:
                    print("    ocr err %s" % e, flush=True)
            rows[o["id"]] = {
                "id": o["id"], "start": o["start_clock"], "end": o["end_clock"],
                "mid_clock": F.clock(w["mid"]), "topic": o["topic"],
                "viewpoint": o["viewpoint"], "category": o["category"],
                "frame": os.path.relpath(jpg, BASE) if okf else "",
                "ok": okf, "vlm_sec": dt, "desc": desc, "text": txt,
            }
            print("    op%-2d %s %s %s %s" % (
                o["id"], F.clock(w["mid"]), "ok " if okf else "FAIL",
                str(desc.get("person", "")).replace("\n", " ")[:70],
                "| " + " / ".join(txt.get("caption") or [])[:50]), flush=True)
        if os.path.exists(mp4):
            os.remove(mp4)

    items = [rows[k] for k in sorted(rows)]
    meta = {"video_id": vid, "title": d.get("title"), "url": url,
            "elapsed_sec": round(time.time() - t0, 1), "items": items}
    json.dump(meta, open(os.path.join(outdir, "meta.json"), "w"),
              ensure_ascii=False, indent=1)
    good = sum(1 for i in items if i["ok"])
    return ("ok" if good == len(items) else "partial"), good, len(items)

def main():
    args = sys.argv[1:]
    force = "--force" in args
    only = set()
    if "--only" in args:
        i = args.index("--only")
        if i + 1 < len(args):
            only = {x.strip() for x in args[i + 1].split(",") if x.strip()}

    vids = [os.path.basename(p)[:-5] for p in sorted(glob.glob(os.path.join(SRC, "*.json")))]
    if only:
        vids = [v for v in vids if v in only]

    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)

    t_all = time.time()
    stat = {"skip": 0, "ok": 0, "partial": 0, "empty": 0}
    total_good = total = 0
    for n, vid in enumerate(vids, 1):
        d = json.load(open(os.path.join(SRC, vid + ".json")))
        n_ops = len(d.get("opinions") or [])
        if not force and done(vid, n_ops):
            stat["skip"] += 1
            print("[%2d/%2d] %s 已完整，跳过" % (n, len(vids), vid), flush=True)
            continue
        print("[%2d/%2d] %s  %s  %d 观点  开始 %.1f 分钟" % (
            n, len(vids), vid, str(d.get("title"))[:48], n_ops, (time.time() - t_all) / 60.0), flush=True)
        try:
            state, good, tot = run_video(vid)
        except Exception as e:
            print("  EXCEPTION %s" % e, flush=True)
            state, good, tot = "partial", 0, n_ops
        stat[state] = stat.get(state, 0) + 1
        total_good += good
        total += tot
        print("  → %s %d/%d  累计 %d/%d  用时 %.1f 分钟" % (
            state, good, tot, total_good, total, (time.time() - t_all) / 60.0), flush=True)

    print("=== 完成 ===", flush=True)
    print(json.dumps(stat, ensure_ascii=False), flush=True)
    print("成功帧 %d / 总观点 %d，总耗时 %.1f 分钟" % (
        total_good, total, (time.time() - t_all) / 60.0), flush=True)

if __name__ == "__main__":
    main()
