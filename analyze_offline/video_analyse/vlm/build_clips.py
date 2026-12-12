import glob
import json
import math
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISSUES = os.path.join(BASE, "out_issues_v3")
FRAMES = os.path.join(BASE, "vlm", "frames")
CLIPS = os.path.join(BASE, "out_clips")
CRAWL = os.path.join(os.path.dirname(os.path.dirname(BASE)), "video_crawl", "output")
PROFILES = os.environ.get("PROFILES_DIR", os.path.join(os.path.dirname(os.path.dirname(BASE)), "examples", "output", "profiles"))
WEB = os.environ.get("WEB_DIR", os.path.join(os.path.dirname(os.path.dirname(BASE)), "web_v1"))
DST = os.path.join(WEB, "data", "typical_clips.json")
SRC_STATIC = os.path.join(WEB, "static", "frames")

MAIN_TOPICS = ("军事", "安全", "外交", "经济", "移民", "贸易", "科技", "能源")

OFFICIAL_KEYS = ("white house", "whitehouse", "potus", "state department", "defense.gov")
AGENCY_KEYS = ("c-span", "cspan", "associated press", "reuters", "congress")

try:
    from PIL import Image
except Exception:
    Image = None

def page_slug_of(dir_slug):
    try:
        stems = [f[:-5] for f in os.listdir(PROFILES) if f.endswith(".json")]
    except OSError:
        return dir_slug
    if dir_slug in stems:
        return dir_slug
    tail = dir_slug.split("_")[-1].lower()
    for s in stems:
        if s.lower() == tail or dir_slug.lower().endswith("_" + s.lower()):
            return s
    return dir_slug

def load_meta():
    out = {}
    for p in glob.glob(os.path.join(CRAWL, "*", "videos.json")):
        slug = page_slug_of(os.path.basename(os.path.dirname(p)))
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        vids = data.get("videos", data) if isinstance(data, dict) else data
        for v in vids:
            if isinstance(v, dict) and v.get("video_id"):
                v = dict(v)
                v["_slug"] = slug
                out[v["video_id"]] = v
    return out

def load_frames(vid):
    p = os.path.join(FRAMES, vid, "meta.json")
    if not os.path.exists(p):
        return {}
    m = json.load(open(p))
    return {it["id"]: it for it in m.get("items") or []}

def load_quality(vid):
    p = os.path.join(FRAMES, vid, "quality.json")
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return {int(k): v for k, v in d.items()}

def load_clip_lines(vid):
    p = os.path.join(CLIPS, vid + ".json")
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return {c["opinion_id"]: c for c in d.get("clips") or []}

def clock_sec(s):
    try:
        h, m, sec = s.split(":")
        return int(h) * 3600 + int(m) * 60 + int(sec)
    except Exception:
        return 0

def copy_frames(vid):
    src = os.path.join(FRAMES, vid)
    dst = os.path.join(SRC_STATIC, vid)
    if not os.path.isdir(src):
        return 0
    os.makedirs(dst, exist_ok=True)
    n = 0
    for f in glob.glob(os.path.join(src, "*.jpg")):
        target = os.path.join(dst, os.path.basename(f))
        if not os.path.exists(target) or os.path.getmtime(f) > os.path.getmtime(target):
            with open(f, "rb") as a, open(target, "wb") as b:
                b.write(a.read())
        n += 1
    return n

def img_size(path):
    if Image is None or not os.path.exists(path):
        return 0, 0
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return 0, 0

def attribution(channel):
    low = (channel or "").lower()
    if any(k in low for k in OFFICIAL_KEYS):
        return "official", "机构官方"
    if any(k in low for k in AGENCY_KEYS):
        return "agency", "通讯社/公共事务"
    return "media", "媒体频道"

def quantile(vals, q):
    if not vals:
        return 0.0
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[i]

def nrm(v, lo, hi, floor=0.35):
    if hi - lo < 1e-9:
        return 1.0
    x = (v - lo) / (hi - lo)
    return floor + (1.0 - floor) * max(0.0, min(1.0, x))

def score_clip(meta, sec, lap_n, face_n, rel):
    views = meta.get("view_count") or 0
    likes = meta.get("like_count") or 0
    eng = min(1.0, math.log10(views + 10) / 7.0)
    like_rate = (likes / views) if views else 0.0
    lrate = min(1.0, like_rate / 0.05)
    if 20 <= sec <= 120:
        dur = 1.0
    elif 8 <= sec < 20:
        dur = 0.6
    else:
        dur = 0.3
    score = (0.20 * eng + 0.10 * lrate + 0.20 * dur +
             0.15 * lap_n + 0.20 * face_n + 0.15 * rel)
    return round(score, 3), {
        "engagement": round(eng, 3),
        "like_rate": round(lrate, 3),
        "duration": dur,
        "sharpness": round(lap_n, 3),
        "face": round(face_n, 3),
        "relevance": rel,
    }

def main():
    only = set(sys.argv[1:])
    files = sorted(glob.glob(os.path.join(ISSUES, "*.json")))
    if only:
        files = [f for f in files if os.path.basename(f)[:-5] in only]

    meta_all = load_meta()
    rows, videos = [], []
    for p in files:
        d = json.load(open(p))
        vid = d["video_id"]
        frames = load_frames(vid)
        if not frames:
            continue
        quality = load_quality(vid)
        clips = load_clip_lines(vid)
        meta = meta_all.get(vid) or {}
        issue_of = {}
        for it in d.get("issues") or []:
            for oid in it.get("opinion_ids") or []:
                issue_of[oid] = {"issue": it.get("issue") or "",
                                 "core": it.get("core") or ""}
        seen_issue = set()

        channel = meta.get("channel") or d.get("channel") or ""
        attrib, attrib_label = attribution(channel)
        nframe = copy_frames(vid)
        videos.append({"video_id": vid, "title": meta.get("title") or d.get("title"),
                       "channel": channel, "attrib": attrib,
                       "views": meta.get("view_count"), "likes": meta.get("like_count"),
                       "frames": nframe, "opinions": len(d["opinions"])})

        lops = [q["lap"] for q in quality.values() if q.get("lap")]
        fps_ = [q["face_ratio"] for q in quality.values()]
        lap_lo, lap_hi = quantile(lops, 0.1), quantile(lops, 0.9)
        fp_lo, fp_hi = quantile(fps_, 0.1), quantile(fps_, 0.9)

        for o in d.get("opinions") or []:
            fr = frames.get(o["id"]) or {}
            if not fr.get("ok"):
                continue
            cl = clips.get(o["id"]) or {}
            q = quality.get(o["id"]) or {}
            lines = cl.get("lines") or []
            summ = " ".join((x.get("text") or "") for x in lines[:8])[:300]
            tx = fr.get("text") or {}
            desc = fr.get("desc") or {}
            start = clock_sec(o["start_clock"])
            end = clock_sec(o["end_clock"])
            sec = max(1, end - start)
            fpath = os.path.join(WEB, "static", "frames", vid, "%02d.jpg" % o["id"])
            w, h = img_size(fpath)
            if not w and q:
                w, h = q.get("w") or 0, q.get("h") or 0

            lap_n = nrm(q.get("lap") or 0, lap_lo, lap_hi) if q else 0.9
            face_n = nrm(q.get("face_ratio") or 0, fp_lo, fp_hi, 0.3) if q else 0.7
            cat = o.get("category") or ""
            rel = 1.0 if cat in MAIN_TOPICS else 0.55
            score, parts = score_clip(meta, sec, lap_n, face_n, rel)

            views = meta.get("view_count") or 0
            likes = meta.get("like_count") or 0
            iinfo = issue_of.get(o["id"]) or {}
            issue_name = iinfo.get("issue") or ""
            issue_first = bool(issue_name) and issue_name not in seen_issue
            if issue_first:
                seen_issue.add(issue_name)
            rows.append({
                "_slug": meta.get("_slug") or "trump",
                "video_id": vid,
                "title": meta.get("title") or d.get("title") or "",
                "description": meta.get("description") or "",
                "channel": channel,
                "channel_id": meta.get("channel_id") or "",
                "attrib": attrib,
                "attrib_label": attrib_label,
                "views": views,
                "likes": likes,
                "comments": meta.get("comment_count"),
                "like_rate": round((likes / views) if views else 0.0, 4),
                "date": meta.get("upload_date") or d.get("upload_date") or "",
                "duration": meta.get("duration") or d.get("duration") or 0,
                "source": meta.get("source") or "",
                "source_type": d.get("source_type") or "",
                "categories": meta.get("categories") or [],
                "has_subtitle": meta.get("has_subtitle"),
                "webpage_url": meta.get("webpage_url") or d.get("webpage_url") or "",
                "opinion_id": o["id"],
                "issue": issue_name,
                "issue_core": iinfo.get("core") or "",
                "issue_first": issue_first,
                "quote": o.get("quote") or "",
                "start": start, "end": end, "clip_seconds": sec,
                "start_clock": o["start_clock"], "end_clock": o["end_clock"],
                "topic": o.get("topic") or "",
                "viewpoint": o.get("viewpoint") or "",
                "category": cat,
                "frame": "frames/%s/%02d.jpg" % (vid, o["id"]),
                "frame_w": w, "frame_h": h,
                "lap": q.get("lap"),
                "face_ratio": q.get("face_ratio"),
                "ocr_caption": tx.get("caption") or [],
                "ocr_backdrop": tx.get("backdrop") or [],
                "scene": desc.get("scene") or "",
                "person": desc.get("person") or "",
                "others": desc.get("others") or "",
                "summary": summ or o.get("viewpoint") or "",
                "score": score,
                "score_parts": parts,
                "lines": [{"t": x.get("t"), "text": x.get("text")} for x in lines],
            })

    rows.sort(key=lambda r: (r["video_id"], r["start"]))
    top = set()
    for vid in sorted({r["video_id"] for r in rows}):
        grp = [r for r in rows if r["video_id"] == vid]
        grp.sort(key=lambda r: -r["score"])
        for r in grp[:3]:
            top.add((r["video_id"], r["opinion_id"]))
    for r in rows:
        r["is_top"] = (r["video_id"], r["opinion_id"]) in top

    groups = {}
    for r in rows:
        groups.setdefault(r.pop("_slug"), []).append(r)

    out = dict(groups)
    out["_meta"] = {
            "source": "out_issues_v3 + vlm/frames（VL2 画面描述 + RapidOCR）+ out_clips 转写 + video_crawl/videos.json 元数据 + vlm/quality.json 画质",
            "videos": videos,
            "clips": len(rows),
            "score_note": "score = 0.20*互动量 + 0.10*赞率 + 0.20*发言时长 + 0.15*清晰度(拉普拉斯) + 0.20*人脸占比(YuNet) + 0.15*议题相关度；画质两项在本视频内做 10/90 分位归一化",
            "note": "视频用 YouTube iframe 嵌入，无需下载；关键帧为 1080p 实拍帧",
        }
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    json.dump(out, open(DST, "w"), ensure_ascii=False, indent=1)
    print("视频 %d 条，片段 %d 个 → %s" % (len(videos), len(rows), DST))
    for v in videos:
        print("  %s  %d 帧  %d 观点  %s  %s" % (v["video_id"], v["frames"], v["opinions"],
                                               v["attrib"], v["channel"]))
    sc = sorted(r["score"] for r in rows)
    print("代表度 min %.3f  中位 %.3f  max %.3f  前三命中 %d" % (
        sc[0], sc[len(sc) // 2], sc[-1], len(top)))

if __name__ == "__main__":
    main()
