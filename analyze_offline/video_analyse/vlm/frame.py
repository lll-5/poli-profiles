import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time

import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "out")
DST = os.path.join(BASE, "vlm", "frames")
TMP = os.environ.get("FRAME_TMP", os.path.join(BASE, ".frametmp"))
YTDLP = os.environ.get("YTDLP_BIN") or shutil.which("yt-dlp") or "yt-dlp"
PROXY = os.environ.get("HTTP_PROXY") or os.environ.get("VLM_PROXY", "")
VLM_URL = "http://127.0.0.1:11500/v1/chat/completions"

PROMPT = (
    "Look at this screenshot from a US political event video. "
    "Describe what you see in three or four flowing sentences, in English, no lists and no headings. "
    "Cover: what kind of event this is and the venue name if it is written on the backdrop; "
    "quote verbatim every readable text on screen such as backdrop lettering, banners or the lower-third caption; "
    "who the main person is and what he is doing at this moment; "
    "and whether other people like reporters, officials or an audience are visible."
)

QS = [
    ("scene",
     "Describe the scene: what kind of event is this, is there a podium, "
     "how many people are visible, are there cameras or an audience?"),
    ("person",
     "Who is the main person in this image and what are they doing right now?"),
    ("others",
     "Besides the main speaker, are there other people visible? "
     "Describe them briefly, for example reporters, officials or audience."),
]

def clock(sec):
    sec = int(max(0, sec))
    return "%02d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)

def grab(url, lo, hi, out_mp4):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    cmd = [YTDLP, "--proxy", PROXY, "--js-runtimes", "deno:" + (os.environ.get("DENO_BIN") or shutil.which("deno") or "deno"), "-f", "137/136/135/bv*[height<=1080]",
           "--download-sections", "*%s-%s" % (clock(lo), clock(hi)),
           "--no-part", "--no-warnings", "--socket-timeout", "20",
           "-o", out_mp4, url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    return r.returncode == 0 and os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 20000

def shot(mp4, jpg, at=1.5):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at), "-i", mp4,
           "-frames:v", "1", "-q:v", "2", jpg]
    subprocess.run(cmd, capture_output=True, timeout=120)
    return os.path.exists(jpg) and os.path.getsize(jpg) > 5000

_ocr = None

def ocr_of(jpg):
    global _ocr
    import cv2
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    img = cv2.imread(jpg)
    if img is None:
        return {"backdrop": [], "caption": []}
    h, w = img.shape[:2]
    if w > 1280:
        sc = 1280.0 / w
        img = cv2.resize(img, (1280, int(h * sc)), interpolation=cv2.INTER_AREA)
    res, _ = _ocr(img)
    out = {"backdrop": [], "caption": []}
    if not res:
        return out
    H = img.shape[0]
    top, bot = [], []
    for box, txt, score in sorted(res, key=lambda x: (x[0][0][1], x[0][0][0])):
        if score < 0.55:
            continue
        t = " ".join(txt.split())
        t = re.sub(r"(?<=\d)O", "0", t)
        if len(t) < 4:
            continue
        (bot if box[0][1] > H * 0.80 else top).append(t)

    uniq = {}
    for t in top:
        k = "".join(t.upper().split())
        if k not in uniq or len(t) > len(uniq[k]):
            uniq[k] = t
    out["backdrop"] = sorted([v for k, v in uniq.items() if len(k) >= 8],
                             key=len, reverse=True)[:6]

    uniq = {}
    for t in bot:
        k = "".join(t.upper().split())
        if k not in uniq or len(t) > len(uniq[k]):
            uniq[k] = t
    out["caption"] = sorted(uniq.values(), key=len, reverse=True)[:4]
    return out

def describe(jpg):
    b64 = base64.b64encode(open(jpg, "rb").read()).decode()
    out, t0 = {}, time.time()
    for key, q in QS:
        payload = {
            "model": "deepseek-vl2",
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
                {"type": "text", "text": q},
            ]}],
            "max_tokens": 180, "temperature": 0.0,
        }
        try:
            r = requests.post(VLM_URL, json=payload, timeout=240)
            out[key] = (r.json()["choices"][0]["message"].get("content") or "").strip()
        except Exception as e:
            out[key] = "ERROR %s" % e
    return out, round(time.time() - t0, 1)

def main():
    vid = sys.argv[1]
    desc_only = "--desc-only" in sys.argv
    ocr_only = "--ocr-only" in sys.argv
    args = [a for a in sys.argv[2:] if not a.startswith("--")]
    limit = int(args[0]) if args else 0
    d = json.load(open(os.path.join(SRC, vid + ".json")))
    ops = d.get("opinions") or []
    if limit:
        ops = ops[:limit]
    url = d.get("webpage_url") or ("https://www.youtube.com/watch?v=" + vid)
    outdir = os.path.join(DST, vid)
    os.makedirs(outdir, exist_ok=True)
    shutil.rmtree(TMP, ignore_errors=True)

    if ocr_only:
        mp = os.path.join(outdir, "meta.json")
        meta = json.load(open(mp))
        t0 = time.time()
        for it in meta["items"]:
            jpg = os.path.join(BASE, it.get("frame") or "")
            if it.get("frame") and os.path.exists(jpg):
                it["text"] = ocr_of(jpg)
                print("op%-2d  cap=%s  bd=%s" % (
                    it["id"],
                    " / ".join(it["text"]["caption"])[:60],
                    " / ".join(it["text"]["backdrop"])[:70]))
        meta["ocr_sec"] = round(time.time() - t0, 1)
        json.dump(meta, open(mp, "w"), ensure_ascii=False, indent=1)
        print("OCR 完成 %d 条，耗时 %.0fs" % (len(meta["items"]), time.time() - t0))
        return

    rows, t_all = [], time.time()
    for o in ops:
        mid = (o["start"] + o["end"]) / 2.0
        lo, hi = max(0, mid - 2), mid + 2
        mp4 = os.path.join(TMP, "s%s.mp4" % o["id"])
        jpg = os.path.join(outdir, "%02d.jpg" % o["id"])
        if desc_only:
            ok = os.path.exists(jpg) and os.path.getsize(jpg) > 5000
        else:
            ok = grab(url, lo, hi, mp4)
            if ok:
                ok = shot(mp4, jpg)
        desc, dt, txt = {}, 0, ""
        if ok:
            desc, dt = describe(jpg)
            txt = ocr_of(jpg)
        rows.append({
            "id": o["id"], "start": o["start_clock"], "end": o["end_clock"],
            "mid_clock": clock(mid), "topic": o["topic"],
            "viewpoint": o["viewpoint"], "category": o["category"],
            "frame": os.path.relpath(jpg, BASE) if ok else "",
            "ok": ok, "vlm_sec": dt, "desc": desc, "text": txt,
        })
        print("[%2d/%2d] op%-2d %s  %s  %s" % (
            len(rows), len(ops), o["id"], clock(mid),
            "ok" if ok else "FAIL",
            str(desc.get("person", "")).replace("\n", " ")[:100]))

    meta = {"video_id": vid, "title": d.get("title"), "url": url,
            "elapsed_sec": round(time.time() - t_all, 1), "items": rows}
    json.dump(meta, open(os.path.join(outdir, "meta.json"), "w"),
              ensure_ascii=False, indent=1)
    print("done %d 条，耗时 %.0fs → %s" % (len(rows), time.time() - t_all, outdir))

if __name__ == "__main__":
    main()
