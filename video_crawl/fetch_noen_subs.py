import argparse, glob, json, os, re, shutil, subprocess, time
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE / "output"
REPORT_OLD = ROOT / "subtitle_report.json"
REPORT_OUT = ROOT / "subtitle_report_noen.json"
AGG = ROOT / "all_people_videos_clean.json"
YT = os.environ.get("YTDLP_BIN") or shutil.which("yt-dlp") or "yt-dlp"
PROXY = os.environ.get("HTTP_PROXY", "")

# 优先语言：英语原文自动轨优先（与既有英文口径一致）；其次非英语原文轨，其余任一可用轨
PREFER = ["en", "en-orig", "ru", "es", "id", "ja", "ko", "ar", "vi", "hi", "th", "yue", "zh"]

INLINE_RE = re.compile(r"<[^>]+>")


def clean_vtt(path):
    """去掉自动轨的逐词 inline 标签：<c>、<00:00:00.200> 等，归一化空行。"""
    raw = open(path, encoding="utf-8").read().splitlines()
    out, seen = [], set()
    for line in raw:
        if "-->" in line or line.startswith("WEBVTT") or line.startswith("Kind:") \
                or line.startswith("Language:") or line.strip() == "":
            out.append(line)
            continue
        txt = INLINE_RE.sub("", line).strip()
        if not txt:
            continue
        if txt not in seen:
            seen.add(txt)
            out.append(txt)
    # 去掉标题头里残留的空行堆叠
    open(path, "w", encoding="utf-8").write("\n".join(out).strip() + "\n")


def load_targets():
    rep = json.load(open(REPORT_OLD, encoding="utf-8"))
    agg = json.load(open(AGG, encoding="utf-8"))
    meta = {}
    for p in agg["people"]:
        for v in p.get("videos", []):
            meta[(p["slug"], v["video_id"])] = v
    jobs = []
    for d in rep["detail"]:
        if d.get("source") != "no english track":
            continue
        v = meta.get((d["slug"], d["video_id"]), {})
        jobs.append({"slug": d["slug"], "video_id": d["video_id"],
                     "url": v.get("webpage_url") or ("https://www.youtube.com/watch?v=" + d["video_id"]),
                     "title": v.get("title", ""), "duration": v.get("duration"),
                     "lang_hint": v.get("language")})
    return jobs


def existing(slug, vid):
    return glob.glob(os.path.join(ROOT, slug, "subs", vid + ".*.vtt"))


def probe(url):
    """返回 (human list, auto list, err)。"""
    try:
        cmd = [YT, "--skip-download", "--no-warnings"]
        if PROXY:
            cmd += ["--proxy", PROXY]
        cmd += ["--print-json", url]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if not p.stdout.strip():
            return [], [], (p.stderr or "")[-200:]
        meta = json.loads(p.stdout)
        sub = meta.get("subtitles") or {}
        auto = meta.get("automatic_captions") or {}
        return list(sub.keys()), list(auto.keys()), ""
    except Exception as e:
        return [], [], str(e)[-200:]


def pick_track(human, auto, hint):
    """返回 (lang, kind) 或 None。kind: human / auto。人工轨优先级高于自动轨。"""
    # 人工轨：hint 优先，其次偏好表
    order = []
    if hint:
        order.append(hint)
    order += [x for x in PREFER if x != hint]
    if human:
        for lang in order:
            if lang in human:
                return lang, "human"
        h = [x for x in human if x != "live_chat"]
        if h:
            return h[0], "human"
    # 自动轨：偏好表（en 在前）
    for lang in order:
        if lang in auto:
            return lang, "auto"
    auto = [x for x in auto if x != "live_chat"]
    if auto:
        return auto[0], "auto"
    return None


def download(url, outdir, vid, lang, kind):
    subs_flag = "--write-subs" if kind == "human" else "--write-auto-subs"
    cmd = [YT, "--skip-download", subs_flag]
    if PROXY:
        cmd += ["--proxy", PROXY]
    cmd += [
           "--sub-langs", lang, "--sub-format", "vtt/best",
           "--no-playlist", "--no-warnings", "--no-progress", "--ignore-errors",
           "-o", os.path.join(outdir, vid + ".%(ext)s"), url]
    subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return glob.glob(os.path.join(outdir, vid + ".*.vtt"))


def write_report(res):
    ok = [r for r in res if r["status"] in ("ok", "skip")]
    none = [r for r in res if r["status"] == "none"]
    out = {"total": len(res), "with_sub": len(ok), "no_sub": len(none),
           "no_sub_list": [{"slug": r["slug"], "video_id": r["video_id"], "reason": r["err"]} for r in none],
           "detail": res}
    json.dump(out, open(REPORT_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def probe_retry(url, tries=2):
    last = ""
    for k in range(tries):
        human, auto, err = probe(url)
        if human or auto:
            return human, auto, ""
        last = err
        time.sleep(2)
    return [], [], last


def download_retry(url, outdir, vid, lang, kind, tries=2):
    for k in range(tries):
        files = download(url, outdir, vid, lang, kind)
        if files:
            return files
        time.sleep(2)
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    jobs = load_targets()
    if a.only:
        want = {x.strip() for x in a.only.split(",") if x.strip()}
        jobs = [j for j in jobs if j["video_id"] in want]
    if a.limit:
        jobs = jobs[:a.limit]
    print("任务数 %d" % len(jobs), flush=True)

    res = []
    t0 = time.time()
    for i, job in enumerate(jobs, 1):
        slug, vid, url = job["slug"], job["video_id"], job["url"]
        outdir = os.path.join(ROOT, slug, "subs")
        os.makedirs(outdir, exist_ok=True)
        if existing(slug, vid):
            f = existing(slug, vid)[0]
            res.append({**job, "status": "skip", "file": os.path.basename(f), "err": ""})
            print("[%d/%d] skip %s" % (i, len(jobs), vid), flush=True)
            continue
        human, auto, err = probe_retry(url)
        track = pick_track(human, auto, job["lang_hint"])
        if not track:
            res.append({**job, "status": "none", "file": "", "source": "probe",
                        "err": (err or "no subtitle track")[-200:]})
            print("[%d/%d] NONE %s %s" % (i, len(jobs), vid, (err or "no track")[:80]), flush=True)
            write_report(res)
            continue
        lang, kind = track
        files = download_retry(url, outdir, vid, lang, kind)
        if files:
            clean_vtt(files[0])
            res.append({**job, "status": "ok", "file": os.path.basename(files[0]),
                        "source": kind, "lang": lang, "err": ""})
            print("[%d/%d] ok %s %s/%s" % (i, len(jobs), vid, kind, lang), flush=True)
        else:
            res.append({**job, "status": "none", "file": "", "source": kind,
                        "err": "download failed lang=%s" % lang})
            print("[%d/%d] FAIL %s lang=%s" % (i, len(jobs), vid, lang), flush=True)
        write_report(res)

    ok = [r for r in res if r["status"] in ("ok", "skip")]
    none = [r for r in res if r["status"] == "none"]
    write_report(res)
    print("\n完成: 有字幕 %d, 失败 %d, 用时 %.1f 分钟" % (len(ok), len(none), (time.time() - t0) / 60), flush=True)
    print("报告:", REPORT_OUT, flush=True)


if __name__ == "__main__":
    main()
