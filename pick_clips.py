import json
import math
import os
import re

BASE = "/data/lwn/workspace/dss/poli_searcher/video_crawl/output"
SLUG = "donald_trump"
OUT_KEY = "trump"
TOP_N = 8
WIN = 12.0

KIND_BONUS = [
    (r"press conference|press briefing", 1.0),
    (r"remarks|statement|address|speech", 0.9),
    (r"interview", 0.6),
    (r"roundtable|meeting|summit", 0.4),
]
NOISE = re.compile(r"^\[(music|applause|laughter|inaudible)\]$", re.I)

def parse_vtt(path):
    segs = []
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return segs
    for i, ln in enumerate(lines):
        if "-->" not in ln:
            continue
        m = re.match(r"(\d+):(\d+):(\d+)[.,](\d+)\s*-->\s*(\d+):(\d+):(\d+)[.,](\d+)", ln)
        if not m:
            continue
        st = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0
        en = int(m.group(5)) * 3600 + int(m.group(6)) * 60 + int(m.group(7)) + int(m.group(8)) / 1000.0
        txt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if not txt or NOISE.match(txt):
            continue
        segs.append((st, en, txt))
    return segs

def merge_overlap(texts):
    acc = []
    for t in texts:
        toks = t.replace(">>", " ").split()
        if not toks:
            continue
        best = 0
        top = min(len(acc), len(toks), 14)
        for k in range(top, 1, -1):
            if acc[-k:] == toks[:k]:
                best = k
                break
        acc.extend(toks[best:])
    return " ".join(acc)

def rep_ratio(text):
    toks = text.split()
    if len(toks) < 8:
        return 0.0
    bg = [tuple(toks[i:i + 2]) for i in range(len(toks) - 1)]
    return 1.0 - len(set(bg)) / float(len(bg))

def best_window(segs, dur):
    if not segs:
        return None
    lo = dur * 0.08
    hi = dur * 0.92
    best = None
    step = 3.0
    t = lo
    while t + WIN < hi:
        chunk = [s for s in segs if t <= s[0] < t + WIN]
        if not chunk:
            t += step
            continue
        merged = merge_overlap([c[2] for c in chunk])
        words = len(merged.split())
        if best is None or words > best[0]:
            best = (words, t, chunk, merged)
        t += step
    if not best:
        return None
    words, start, chunk, merged = best
    end = min(start + WIN, chunk[-1][1] + 1.0, dur)
    if end - start < 6:
        end = min(start + WIN, dur)
    return {"start": round(start, 1), "end": round(end, 1), "words": words, "text": merged}

def main():
    vpath = os.path.join(BASE, SLUG, "videos.json")
    data = json.load(open(vpath))
    vids = data.get("videos", data) if isinstance(data, dict) else data

    rows = []
    for v in vids:
        vid = v["video_id"]
        vtt = os.path.join(BASE, SLUG, "subs", vid + ".en.vtt")
        if not os.path.exists(vtt) or os.path.getsize(vtt) < 100:
            continue
        dur = float(v.get("duration") or 0)
        if dur < 20:
            continue
        segs = parse_vtt(vtt)
        w = best_window(segs, dur)
        if not w:
            continue
        title = v.get("title") or ""
        bonus = 0.0
        for pat, b in KIND_BONUS:
            if re.search(pat, title, re.I):
                bonus = max(bonus, b)
                break
        density = w["words"] / max(1.0, (w["end"] - w["start"]))
        rep = rep_ratio(w["text"])
        if rep > 0.22:
            continue
        rows.append({
            "video_id": vid,
            "title": title,
            "channel": v.get("channel") or "",
            "upload_date": v.get("upload_date") or "",
            "duration": round(dur, 1),
            "view_count": v.get("view_count") or 0,
            "like_count": v.get("like_count") or 0,
            "start": w["start"],
            "end": w["end"],
            "clip_seconds": round(w["end"] - w["start"], 1),
            "words": w["words"],
            "density": round(density, 2),
            "repeat_ratio": round(rep, 2),
            "kind_bonus": bonus,
            "quote": w["text"],
            "webpage_url": "https://www.youtube.com/watch?v=%s" % vid,
        })

    def norm(vals):
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            return [0.5] * len(vals)
        return [(x - lo) / (hi - lo) for x in vals]

    dn = norm([r["density"] for r in rows])
    hn = norm([math.log10(1 + r["view_count"]) for r in rows])
    for r, d, h in zip(rows, dn, hn):
        r["score"] = round(100 * (0.45 * d + 0.30 * h + 0.25 * r["kind_bonus"]), 1)

    rows.sort(key=lambda r: -r["score"])
    top = rows[:TOP_N]
    out = {
        OUT_KEY: top,
        "_meta": {
            "source": "youtube 字幕 + 元数据（未下载视频，Q/F 画面指标待补）",
            "pool": len(rows),
            "picked": len(top),
            "window_seconds": WIN,
        },
    }
    dst = "/data/lwn/workspace/dss/poli_searcher/web_v1/data/typical_clips.json"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    json.dump(out, open(dst, "w"), ensure_ascii=False, indent=1)
    print("候选池 %d, 输出 %d -> %s" % (len(rows), len(top), dst))
    for r in top:
        print("  %.1f分 %.1fs-%0.1fs %s | %s" % (r["score"], r["start"], r["end"],
                                               r["video_id"], r["title"][:56]))

if __name__ == "__main__":
    main()
