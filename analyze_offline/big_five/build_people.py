import argparse
import glob
import html
import json
import os
import time
import re
import statistics

BASE = os.path.dirname(os.path.abspath(__file__))
CLIP_DIR = os.path.join(BASE, "..", "video", "out_clips")
CRAWL = os.path.join(BASE, "..", "..", "video_crawl", "output")
WEB_STATIC = os.path.join(BASE, "..", "..", "web_v1", "static")
PROFILE_DIR = os.path.join(BASE, "..", "..", "web_v1", "data", "profiles")
OUT_DIR = os.path.join(BASE, "output", "video")
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- 字幕清洗（口径与 clean_manifest.py 一致，另加 HTML 实体与方括号标记） ----------

REPORTER_CALL = re.compile(
    r"(mr\.?\s*(president|secretary|speaker|governor|vice)|reporter|journalist|"
    r"excuse me|thank you|thanks|sir,?|ma'am)", re.I)
QUESTION_WORD = re.compile(
    r"^\s*(what|where|when|why|who|how|which|whose|whom|do|does|did|is|are|was|were|"
    r"can|could|will|would|should|have|has|isn't|aren't|didn't|don't|doesn't|wouldn't)\b", re.I)
SENT_END = re.compile(r"[.!?。！？｡]$")
ARROW = re.compile(r"^\s*>>")
BRACKET = re.compile(r"^\s*[\[(（【][^\]）】]{0,40}[\])）】]\s*$")   # [Music] (applause) 之类
MIN_WORDS = 12


def norm_lines(clip):
    out = []
    for x in clip.get("lines") or []:
        t = html.unescape((x.get("text") or "")).replace("\u200b", " ").strip()
        t = re.sub(r"\s+", " ", t)
        if not t or BRACKET.match(t):
            continue
        out.append(t)
    return out


def reporter_segments(utterances):
    drop = set()
    n = len(utterances)
    for i, u in enumerate(utterances):
        u = u.strip()
        if not u:
            continue
        if ARROW.match(u):
            drop.add(i)
            j = i + 1
            while j < n and not SENT_END.search(utterances[j].strip()):
                drop.add(j)
                j += 1
            if j < n:
                drop.add(j)
            continue
        if REPORTER_CALL.search(u):
            drop.add(i)
            j = i + 1
            while j < n and not SENT_END.search(utterances[j].strip()):
                drop.add(j)
                j += 1
            continue
        if QUESTION_WORD.match(u) and "?" in u:
            drop.add(i)
    return drop


def merge_fragments(utterances):
    merged, buf = [], ""
    for u in utterances:
        u = u.strip()
        if not u:
            continue
        buf = (buf + " " + u) if buf else u
        words = len(buf.split()) if " " in buf else len(buf)
        if SENT_END.search(u) or words >= MIN_WORDS:
            merged.append(re.sub(r"\s+", " ", buf).strip())
            buf = ""
    if buf:
        merged.append(re.sub(r"\s+", " ", buf).strip())
    return merged


def clean(lines):
    drop = reporter_segments(lines)
    kept = [u for i, u in enumerate(lines) if i not in drop]
    return merge_fragments(kept)


def clock_sec(s):
    try:
        parts = [int(x) for x in str(s).split(":")]
    except (ValueError, AttributeError):
        return 0.0
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return float(parts[0]) if parts else 0.0


def to_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


# ---------- 人事归属 ----------

def load_people():
    """slug -> {vid: meta}"""
    people = {}
    for d in sorted(os.listdir(CRAWL)):
        vj = os.path.join(CRAWL, d, "videos.json")
        if not os.path.exists(vj):
            continue
        try:
            vs = json.load(open(vj, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(vs, dict):
            vs = vs.get("videos") or list(vs.values())
        m = {}
        for v in vs:
            if isinstance(v, dict) and (v.get("video_id") or ""):
                m[v["video_id"]] = v
        if m:
            people[d] = m
    return people


def speaker_of(slug):
    p = os.path.join(PROFILE_DIR, slug + ".json")
    if os.path.exists(p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            nm = d.get("official_name") or ""
            if nm:
                return nm
            fields = d.get("fields") or {}
            nm = ((fields.get("name") or {}).get("value") or "")
            if nm:
                return nm
        except (OSError, ValueError):
            pass
    return slug.replace("_", " ").title()


def frame_of(vid, oid):
    """帧文件形如 static/frames/<vid>/01.jpg；没有就返回空。"""
    try:
        n = int(oid)
    except (TypeError, ValueError):
        return ""
    rel = "frames/%s/%02d.jpg" % (vid, n)
    if os.path.exists(os.path.join(WEB_STATIC, rel)):
        return rel
    return ""


# ---------- 主流程 ----------

def build(slug, vmeta):
    rows, dropped, zero, noframe = [], [], [], []
    for vid, meta in vmeta.items():
        f = os.path.join(CLIP_DIR, vid + ".json")
        if not os.path.exists(f):
            zero.append((vid, meta.get("title", "")))
            continue
        try:
            c = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        title = c.get("title") or meta.get("title") or ""
        views = to_int(meta.get("view_count"))
        likes = to_int(meta.get("like_count"))
        comments = to_int(meta.get("comment_count"))
        for clip in c.get("clips") or []:
            raw = norm_lines(clip)
            if len(raw) < 2:
                continue
            lines = clean(raw)
            if len(lines) < 2:
                dropped.append((vid, clip.get("topic", ""), "clean 后不足 2 句"))
                continue
            fr = frame_of(vid, clip.get("opinion_id"))
            if not fr:
                noframe.append({"video_id": vid, "opinion_id": clip.get("opinion_id"),
                                "start": clip.get("start"), "viewpoint": clip.get("viewpoint", "")[:60]})
                continue
            s = clock_sec(clip.get("start"))
            e = clock_sec(clip.get("end"))
            rows.append({
                "video_id": vid,
                "title": title,
                "date": c.get("date") or meta.get("upload_date") or "",
                "channel": c.get("channel") or meta.get("channel") or "",
                "webpage_url": c.get("webpage_url") or meta.get("webpage_url") or "",
                "duration": to_int(meta.get("duration")) or to_int(c.get("duration")),
                "views": views,
                "likes": likes,
                "comments": comments,
                "opinion_id": clip.get("opinion_id"),
                "topic": clip.get("topic", ""),
                "viewpoint": clip.get("viewpoint", ""),
                "quote": clip.get("viewpoint", ""),
                "category": clip.get("category", ""),
                "start": s,
                "end": e,
                "clip_seconds": round(max(1.0, e - s), 1),
                "start_clock": clip.get("start"),
                "end_clock": clip.get("end"),
                "frame": fr,
                "lines": lines,
            })

    rows.sort(key=lambda r: (r["video_id"], r["start"]))
    uniq, seen = [], set()
    for r in rows:
        k = (r["video_id"], r["start"], r["end"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)

    out = {
        "slug": slug,
        "speaker": speaker_of(slug),
        "video_count": len({r["video_id"] for r in uniq}),
        "clip_count": len(uniq),
        "videos": sorted({r["video_id"] for r in uniq}),
        "clips": uniq,
    }
    dst = os.path.join(OUT_DIR, slug + "_clips.json")

    # 硬约束：无截图的片段一条都不入库；其余照常产出，拒收逐条留痕
    out["clip_count"] = len(uniq)
    out["video_count"] = len({r["video_id"] for r in uniq})
    out["videos"] = sorted({r["video_id"] for r in uniq})
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    lens = [len(r["lines"]) for r in uniq]
    if noframe:
        rep = os.path.join(OUT_DIR, "_noframe_" + slug + ".json")
        json.dump({"slug": slug, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "count": len(noframe), "items": noframe},
                  open(rep, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("%-16s %-24s clips=%4d videos=%3d 拒收无截图 %d 条 → %s" % (
            slug, out["speaker"], out["clip_count"], out["video_count"],
            len(noframe), os.path.basename(rep)))
    else:
        print("%-16s %-24s clips=%4d videos=%3d 帧覆盖=100%% 句数中位=%s 丢=%d 无片段视频=%d" % (
            slug, out["speaker"], out["clip_count"], out["video_count"],
            (statistics.median(lens) if lens else 0), len(dropped), len(zero)))
    return dict(out, ok=(not noframe), noframe=len(noframe), dropped=len(dropped))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default="", help="只处理某个人")
    ap.add_argument("--skip", default="", help="跳过的人，逗号分隔")
    a = ap.parse_args()

    people = load_people()
    skip = set(x.strip() for x in a.skip.split(",") if x.strip())
    todo = [a.slug] if a.slug else [s for s in people if s not in skip]
    missing = [s for s in todo if s not in people]
    for s in missing:
        print("无抓取目录:", s)
    todo = [s for s in todo if s in people]

    total = 0
    bad = []
    for s in todo:
        r = build(s, people[s])
        total += r["clip_count"]
        if not r.get("ok"):
            bad.append((s, r.get("noframe", 0)))
    print("-" * 78)
    print("人数 %d，片段合计 %d" % (len(todo), total))
    if bad:
        print("!! %d 人存在无截图片段，已从数据中剔除并留痕：" % len(bad))
        for s, n in bad:
            print("   %-18s %d 条" % (s, n))
        print("（这些片段没有画面，无法做说话人核验，按硬约束不入库）")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
