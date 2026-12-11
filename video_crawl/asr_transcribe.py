"""对作者关闭字幕(TranscriptsDisabled)的视频：下载音频 -> faster-whisper 本地转写 -> 输出 vtt。"""
import argparse, glob, json, os, shutil, subprocess, time, traceback
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE / "output"
AUDIO_DIR = BASE / "media" / "audio"
MODEL_DIR = BASE / "media" / "asr_models"
REPORT_OLD = ROOT / "subtitle_report.json"
REPORT_OUT = ROOT / "subtitle_report_asr.json"

YT_DLP = os.environ.get("YTDLP_BIN") or shutil.which("yt-dlp") or "yt-dlp"
PROXY = os.environ.get("HTTP_PROXY", "")
if PROXY:
    os.environ.setdefault("HTTPS_PROXY", PROXY)

# 模型与硬件
DEFAULT_MODEL = "medium"
DEVICE = "cuda"
CUDA_INDEX = 1
COMPUTE_TYPE = "int8_float16"

os.makedirs(AUDIO_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)
# 模型走国内镜像直连；缓存目录限定在工程内 media
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HF_HOME"] = MODEL_DIR
os.environ["HUGGINGFACE_HUB_CACHE"] = MODEL_DIR
# 禁用 hf-xet：其 read-token 接口在镜像上被限流会挂起，改走普通 HTTP resolve 直连
os.environ["HF_HUB_DISABLE_XET"] = "1"


def fmt_ts(sec):
    if sec is None:
        sec = 0.0
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600 * 1000)
    m, ms = divmod(ms, 60 * 1000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d.%03d" % (h, m, s, ms)


def load_targets():
    rep = json.load(open(REPORT_OLD, encoding="utf-8"))
    targets = [x for x in rep["no_sub_list"]
               if (x.get("reason") or "").startswith("TranscriptsDisabled")]
    # 补 webpage_url
    agg = json.load(open(os.path.join(ROOT, "all_people_videos_clean.json"), encoding="utf-8"))
    idx = {}
    for p in agg["people"]:
        for v in p["videos"]:
            idx[(p["slug"], v["video_id"])] = v
    jobs = []
    for x in targets:
        v = idx.get((x["slug"], x["video_id"]), {})
        url = v.get("webpage_url") or ("https://www.youtube.com/watch?v=" + x["video_id"])
        jobs.append({"slug": x["slug"], "video_id": x["video_id"], "url": url,
                     "title": v.get("title", ""), "duration": v.get("duration")})
    return jobs


def already_has(slug, vid):
    outdir = os.path.join(ROOT, slug, "subs")
    return glob.glob(os.path.join(outdir, vid + ".*.vtt"))


def download_audio(job):
    vid = job["video_id"]
    out_tmpl = os.path.join(AUDIO_DIR, vid + ".%(ext)s")
    # 只取最佳音频，转 m4a；不下载视频
    cmd = [YT_DLP, "--socket-timeout", "25"]
    if PROXY:
        cmd += ["--proxy", PROXY]
    cmd += [
           "-x", "--audio-format", "m4a", "--audio-quality", "5",
           "--no-playlist", "--no-warnings", "--no-progress", "--ignore-errors",
           "-o", out_tmpl, job["url"]]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    files = glob.glob(os.path.join(AUDIO_DIR, vid + ".*"))
    files = [f for f in files if not f.endswith(".json")]
    if files:
        return files[0], ""
    return None, (p.stderr or p.stdout or "no audio file")[-300:]


def write_report(res, model_name, gpu, report_path):
    ok = [r for r in res if r["status"] in ("ok", "skip")]
    none = [r for r in res if r["status"] == "none"]
    out = {"total": len(res), "with_sub": len(ok), "no_sub": len(none),
           "model": model_name, "device": gpu,
           "no_sub_list": [{"slug": r["slug"], "video_id": r["video_id"], "reason": r["err"]} for r in none],
           "detail": res}
    json.dump(out, open(report_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def write_vtt(slug, vid, segments, lang, model_name):
    outdir = os.path.join(ROOT, slug, "subs")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, vid + ".whisper.vtt")
    lines = ["WEBVTT", "Kind: captions", "Language: %s" % (lang or "und"), ""]
    for seg in segments:
        text = (seg.text or "").strip()
        if not text:
            continue
        lines.append("%s --> %s" % (fmt_ts(seg.start), fmt_ts(seg.end)))
        lines.append(text)
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--keep-audio", action="store_true", help="保留音频文件（默认转写后删除）")
    ap.add_argument("--gpu", type=int, default=CUDA_INDEX)
    ap.add_argument("--report", default=REPORT_OUT)
    ap.add_argument("--only", default="", help="仅处理指定 video_id，逗号分隔")
    a = ap.parse_args()

    jobs = load_targets()
    if a.only:
        want = set(x.strip() for x in a.only.split(",") if x.strip())
        jobs = [j for j in jobs if j["video_id"] in want]
    if a.limit:
        jobs = jobs[:a.limit]

    print("任务数 %d 模型 %s 设备 %s:%d" % (len(jobs), a.model, DEVICE, a.gpu), flush=True)

    from faster_whisper import WhisperModel
    t0 = time.time()
    model = WhisperModel(a.model, device=DEVICE, device_index=a.gpu,
                         compute_type=COMPUTE_TYPE, download_root=MODEL_DIR)
    print("模型加载完成 %.0fs" % (time.time() - t0), flush=True)

    res = []
    for i, job in enumerate(jobs, 1):
        slug, vid, url = job["slug"], job["video_id"], job["url"]
        if already_has(slug, vid):
            res.append({**job, "status": "skip", "file": os.path.basename(already_has(slug, vid)[0]),
                        "source": "whisper", "err": ""})
            print("[%d/%d] skip %s" % (i, len(jobs), vid), flush=True)
            continue
        audio = None
        try:
            audio, err = download_audio(job)
            if not audio:
                raise RuntimeError("audio download failed: " + err)
            segments, info = model.transcribe(audio, vad_filter=True,
                                              vad_parameters=dict(min_silence_duration_ms=500))
            segs = list(segments)
            if not segs:
                raise RuntimeError("empty transcription")
            path = write_vtt(slug, vid, segs, info.language, a.model)
            res.append({**job, "status": "ok", "file": os.path.basename(path),
                        "source": "whisper", "lang": info.language,
                        "lang_prob": round(info.language_probability, 3),
                        "segments": len(segs), "err": ""})
            print("[%d/%d] ok %s lang=%s segs=%d" % (i, len(jobs), vid, info.language, len(segs)), flush=True)
        except Exception as e:
            res.append({**job, "status": "none", "file": "", "source": "whisper",
                        "err": (str(e) or "")[-300:]})
            print("[%d/%d] FAIL %s %s" % (i, len(jobs), vid, str(e)[:120]), flush=True)
        finally:
            if audio and not a.keep_audio:
                for f in glob.glob(os.path.join(AUDIO_DIR, vid + ".*")):
                    try:
                        os.remove(f)
                    except OSError:
                        pass
            # 每条完成即落盘，防中断丢结果
            write_report(res, a.model, "%s:%d" % (DEVICE, a.gpu), a.report)

    ok = [r for r in res if r["status"] in ("ok", "skip")]
    none = [r for r in res if r["status"] == "none"]
    write_report(res, a.model, "%s:%d" % (DEVICE, a.gpu), a.report)
    print("\n完成: 有字幕 %d, 失败 %d, 用时 %.1f 分钟" %
          (len(ok), len(none), (time.time() - t0) / 60), flush=True)
    print("报告:", a.report, flush=True)


if __name__ == "__main__":
    main()
