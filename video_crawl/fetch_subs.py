import argparse, json, os, shutil, subprocess, glob, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE / "output"
YT = os.environ.get("YTDLP_BIN") or shutil.which("yt-dlp") or "yt-dlp"
PROXY = os.environ.get("HTTP_PROXY", "")


def run(url, outdir, human, timeout=90):
    cmd = [YT, "--skip-download"]
    if PROXY:
        cmd += ["--proxy", PROXY]
    cmd += [
           "--write-subs" if human else "--write-auto-subs",
           "--sub-langs", "en,en-orig",
           "--sub-format", "vtt/best", "--convert-subs", "vtt",
           "--no-warnings", "--no-progress", "--ignore-errors",
           "-o", os.path.join(outdir, "%(id)s.%(ext)s"), url]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (p.stderr or "")[-300:]
    except subprocess.TimeoutExpired:
        return "timeout"


def pick_one(files):
    """只留一份：优先 en，其次 en-orig，再其它"""
    def rank(f):
        b = os.path.basename(f)
        if b.endswith(".en.vtt"):
            return 0
        if b.endswith(".en-orig.vtt"):
            return 1
        return 2
    return sorted(files, key=rank)[0]


def job(args):
    slug, v = args
    vid = v["video_id"]
    outdir = os.path.join(ROOT, slug, "subs")
    os.makedirs(outdir, exist_ok=True)
    pat = os.path.join(outdir, vid + ".*.vtt")

    got = glob.glob(pat)
    if got:
        keep = pick_one(got)
        for f in got:
            if f != keep:
                os.remove(f)
        return slug, vid, "skip", os.path.basename(keep), "human" if keep.endswith(".en.vtt") else "auto"

    url = v.get("webpage_url") or ("https://www.youtube.com/watch?v=" + vid)
    err = run(url, outdir, human=True)
    files = glob.glob(pat)
    src = "human"
    if not files:
        err = run(url, outdir, human=False)
        files = glob.glob(pat)
        src = "auto"
    if not files:
        return slug, vid, "none", "", err.strip()[-180:]

    keep = pick_one(files)
    for f in files:
        if f != keep:
            os.remove(f)
    return slug, vid, "ok", os.path.basename(keep), src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--report", default=str(ROOT / "subtitle_report.json"))
    a = ap.parse_args()

    jobs = []
    agg = json.load(open(os.path.join(ROOT, "all_people_videos_clean.json")))
    for p in agg["people"]:
        slug = p["slug"]
        f = os.path.join(ROOT, slug, "videos.json")
        if not os.path.exists(f):
            continue
        data = json.load(open(f))
        vids = data.get("videos", []) if isinstance(data, dict) else data
        for v in vids:
            jobs.append((slug, v))
    if a.limit:
        jobs = jobs[:a.limit]
    print("任务数 %d, 并发 %d" % (len(jobs), a.workers), flush=True)

    res = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(job, j) for j in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            res.append(f.result())
            if i % 20 == 0 or i == len(jobs):
                ok = sum(1 for x in res if x[2] in ("ok", "skip"))
                print("[%d/%d] ok=%d none=%d %.0fs" % (i, len(jobs), ok, i - ok, time.time() - t0), flush=True)

    ok = [r for r in res if r[2] in ("ok", "skip")]
    none = [r for r in res if r[2] == "none"]
    human = sum(1 for r in res if r[4] == "human" and r[2] in ("ok", "skip"))
    out = {
        "total": len(res), "with_sub": len(ok), "no_sub": len(none),
        "human": human, "auto": len(ok) - human,
        "no_sub_list": [{"slug": r[0], "video_id": r[1], "err": r[5]} for r in none],
        "detail": [{"slug": r[0], "video_id": r[1], "status": r[2], "file": r[3], "source": r[4]} for r in res],
    }
    json.dump(out, open(a.report, "w"), ensure_ascii=False, indent=2)
    print("\n完成: 有字幕 %d (人工 %d / 自动 %d), 无字幕 %d, 用时 %.0f 分钟"
          % (len(ok), human, len(ok) - human, len(none), (time.time() - t0) / 60))
    print("报告:", a.report)


if __name__ == "__main__":
    main()
