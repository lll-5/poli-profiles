import argparse, json, os, time, re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROXY = os.environ.get("HTTP_PROXY", "")
if PROXY:
    os.environ.setdefault("HTTPS_PROXY", PROXY)

from youtube_transcript_api import YouTubeTranscriptApi

BASE = Path(__file__).resolve().parent
ROOT = BASE / "output"
API = YouTubeTranscriptApi()
BLOCK = ("IpBlocked", "RequestBlocked", "TooManyRequests")


def ts(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d.%03d" % (h, m, s, ms)


def to_vtt(snippets):
    out = ["WEBVTT", ""]
    for sn in snippets:
        txt = re.sub(r"\s+", " ", sn.text).strip()
        if not txt:
            continue
        out.append("%s --> %s" % (ts(sn.start), ts(sn.start + (sn.duration or 0))))
        out.append(txt)
        out.append("")
    return "\n".join(out)


def pick_track(api, vid):
    tracks = list(api.list(vid))
    for t in tracks:
        if t.language_code in ("en-US", "en-GB", "en") and not t.is_generated:
            return t
    for t in tracks:
        if t.language_code == "en":
            return t
    for t in tracks:
        if t.language_code.startswith("en"):
            return t
    return None


def fetch_one(slug, v):
    vid = v["video_id"]
    outdir = os.path.join(ROOT, slug, "subs")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, vid + ".en.vtt")
    if os.path.exists(path) and os.path.getsize(path) > 100:
        return slug, vid, "skip", ""
    last = ""
    for attempt in range(3):
        try:
            tr = pick_track(API, vid)
            if tr is None:
                return slug, vid, "no_en", ""
            data = tr.fetch()
            vtt = to_vtt(data.snippets)
            if len(vtt) < 100:
                return slug, vid, "empty", ""
            open(path, "w").write(vtt)
            return slug, vid, "ok", ("auto" if tr.is_generated else "human")
        except Exception as e:
            last = type(e).__name__
            if last in BLOCK:
                time.sleep(4 * (attempt + 1))
                continue
            if last == "TranscriptsDisabled":
                return slug, vid, "disabled", last
            return slug, vid, "fail", "%s: %s" % (last, str(e)[:80])
    return slug, vid, "blocked", last


def run_round(jobs, workers, sleep_s, tag, log):
    res = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_one, s, v): (s, v) for s, v in jobs}
        n = 0
        for f in as_completed(futs):
            r = f.result()
            res.append(r)
            n += 1
            print("  [明细] %s %s -> %s %s" % (r[0], r[1], r[2], r[3]), flush=True)
            time.sleep(sleep_s)
            if n % 20 == 0 or n == len(jobs):
                ok = sum(1 for x in res if x[2] in ("ok", "skip"))
                bl = sum(1 for x in res if x[2] == "blocked")
                print("[%s %d/%d] ok=%d blocked=%d %.0fs" % (tag, n, len(jobs), ok, bl, time.time() - t0), flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--sleep", type=float, default=0.5)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--report", default=os.path.join(ROOT, "subtitle_report.json"))
    a = ap.parse_args()

    jobs = []
    agg = json.load(open(os.path.join(ROOT, "all_people_videos_clean.json")))
    for p in agg["people"]:
        f = os.path.join(ROOT, p["slug"], "videos.json")
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        for v in (d.get("videos", []) if isinstance(d, dict) else d):
            jobs.append((p["slug"], v))

    all_res = []
    for r in range(a.rounds):
        todo = []
        for s, v in jobs:
            path = os.path.join(ROOT, s, "subs", v["video_id"] + ".en.vtt")
            if os.path.exists(path) and os.path.getsize(path) > 100:
                continue
            todo.append((s, v))
        if not todo:
            break
        print("=== 第 %d 轮, 待处理 %d ===" % (r + 1, len(todo)), flush=True)
        res = run_round(todo, a.workers, a.sleep, "R%d" % (r + 1), None)
        all_res.extend(res)
        blocked = [x for x in res if x[2] == "blocked"]
        print("  第 %d 轮结束: 拿到 %d, 被拦 %d, 其它失败 %d"
              % (r + 1, sum(1 for x in res if x[2] in ("ok", "skip")), len(blocked),
                 len(res) - len(blocked) - sum(1 for x in res if x[2] in ("ok", "skip"))), flush=True)
        if blocked and r < a.rounds - 1:
            print("  冷却 90s 后重试被拦的 %d 条" % len(blocked), flush=True)
            time.sleep(90)

    # 汇总
    detail = []
    for p in agg["people"]:
        s = p["slug"]
        f = os.path.join(ROOT, s, "videos.json")
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        for v in (d.get("videos", []) if isinstance(d, dict) else d):
            path = os.path.join(ROOT, s, "subs", v["video_id"] + ".en.vtt")
            has = os.path.exists(path) and os.path.getsize(path) > 100
            detail.append({"slug": s, "video_id": v["video_id"], "file": os.path.basename(path) if has else "",
                           "ok": has, "duration": v.get("duration")})

    hdr = {}
    for x in all_res:
        hdr[(x[0], x[1])] = x
    human = sum(1 for k, x in hdr.items() if x[3] == "human")
    auto = sum(1 for k, x in hdr.items() if x[3] == "auto")
    okn = sum(1 for d in detail if d["ok"])
    miss = [d for d in detail if not d["ok"]]
    out = {
        "total": len(detail), "with_sub": okn, "no_sub": len(miss),
        "human": human, "auto": auto,
        "by_person": {},
        "missing": [{"slug": d["slug"], "video_id": d["video_id"],
                     "reason": hdr.get((d["slug"], d["video_id"]), (0, 0, 0, "not tried"))[3]} for d in miss],
    }
    for d in detail:
        b = out["by_person"].setdefault(d["slug"], {"total": 0, "with_sub": 0})
        b["total"] += 1
        b["with_sub"] += 1 if d["ok"] else 0
    json.dump(out, open(a.report, "w"), ensure_ascii=False, indent=2)
    print("\n最终: %d/%d 有字幕（人工 %d / 自动 %d），缺 %d"
          % (okn, len(detail), human, auto, len(miss)), flush=True)
    print("报告:", a.report, flush=True)


if __name__ == "__main__":
    main()
