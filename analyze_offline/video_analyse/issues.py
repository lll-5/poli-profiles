import concurrent.futures as cf
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config
import llm

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_issues")
DST_V3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_issues_v3")
SEG_GAP = 60.0

SYS = "你是政治新闻分析助手。只输出合法 JSON，不要解释。"

TPL = """下面是同一个人在一段视频中的全部观点，按时间排列（原文可能是英语、西语或其他语言，理解其含义即可）。

视频：{title}（{dur:.0f} 分钟，共 {n} 条观点）

{lines}

请把这些观点归并成若干「议题」。

规则：
1. 每条观点必须且只能归入一个议题；编号 1-{n} 不能遗漏、不能重复
2. 同一议题内的观点围绕同一件事——同一项政策、同一起事件、同一类主张
3. 议题数量由内容决定
4. 议题名要具体，写「伊朗核设施行动」而不是「军事行动」，
   因为不同视频的议题要靠名字串联起来
5. 议题名保持中立，不要用「伟大」「失败」「荒谬」这类评价词
6. 每个议题给一句 core，不超过 40 字，概括这组观点的主要主张

只输出这个格式的 JSON：
{{"issues":[{{"issue":"议题名","opinion_ids":[6,7],"core":"一句话"}}]}}"""

def build_user(d):
    lines = []
    for o in d["opinions"]:
        lines.append("%d  %s-%s  [%s] %s｜%s" % (
            o["id"], o["start_clock"], o["end_clock"],
            o["category"], o["topic"], o["viewpoint"]))
    return TPL.format(title=(d.get("title") or "")[:60],
                      dur=(d.get("duration") or 0) / 60,
                      n=len(d["opinions"]),
                      lines="\n".join(lines))

def segments_of(ids, ops, gap=SEG_GAP):
    idset = set(ids)
    others = [ops[k - 1]["start"] for k in range(1, len(ops) + 1) if k not in idset]
    segs = []
    for i in sorted(ids):
        o = ops[i - 1]
        if segs and o["start"] - segs[-1]["end"] <= gap:
            lo, hi = segs[-1]["end"], o["start"]
            if not any(lo <= t < hi for t in others):
                segs[-1]["end"] = max(segs[-1]["end"], o["end"])
                continue
        segs.append({"start": o["start"], "end": o["end"]})
    return [{"start": config_clock(s["start"]), "end": config_clock(s["end"]),
             "start_sec": round(s["start"], 1), "end_sec": round(s["end"], 1)}
            for s in segs]

def config_clock(sec):
    sec = int(max(0, sec))
    return "%02d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)

def call(d):
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": build_user(d)}]
    r = llm.chat(msgs, max_tokens=3200)
    data = llm.json_of(r["content"]) or llm.json_of(r["reasoning"])
    if data is None and r.get("finish") == "length":
        r = llm.chat(msgs, max_tokens=5000)
        data = llm.json_of(r["content"]) or llm.json_of(r["reasoning"])
    return data

def one(path):
    vid = os.path.basename(path)[:-5]
    d = json.load(open(path))
    ops = d.get("opinions") or []
    if not ops:
        return vid, 0, 0, "无观点"

    data = call(d)
    if not data or not isinstance(data.get("issues"), list):
        return vid, 0, 0, "解析失败"

    n = len(ops)
    used, issues, dup = [], [], []
    for it in data["issues"]:
        name = str(it.get("issue") or "").strip()
        ids = []
        for x in (it.get("opinion_ids") or []):
            try:
                k = int(x)
            except (TypeError, ValueError):
                continue
            if 1 <= k <= n and k not in used:
                used.append(k)
                ids.append(k)
        if not name or not ids:
            continue
        issues.append({
            "issue": name[:40],
            "core": str(it.get("core") or "").strip()[:120],
            "category": ops[ids[0] - 1]["category"],
            "opinion_ids": sorted(ids),
            "segments": segments_of(ids, ops),
            "total_sec": round(sum(ops[k - 1]["seconds"] for k in ids), 1),
            "count": len(ids),
        })

    missing = [k for k in range(1, n + 1) if k not in used]
    if missing:
        for k in missing:
            o = ops[k - 1]
            issues.append({
                "issue": o["topic"],
                "core": o["viewpoint"][:120],
                "category": o["category"],
                "opinion_ids": [k],
                "segments": segments_of([k], ops),
                "total_sec": o["seconds"],
                "count": 1,
            })

    issues.sort(key=lambda x: min(x["opinion_ids"]))
    for i, it in enumerate(issues, 1):
        it["issue_id"] = i

    result = {
        "video_id": vid,
        "title": d.get("title", ""),
        "channel": d.get("channel", ""),
        "date": d.get("upload_date", ""),
        "duration": d.get("duration"),
        "webpage_url": d.get("webpage_url", ""),
        "source_type": d.get("source_type"),
        "issue_count": len(issues),
        "opinion_count": n,
        "issues": issues,
        "opinions": ops,
    }
    os.makedirs(DST, exist_ok=True)
    txt = json.dumps(result, ensure_ascii=False, indent=1)
    open(os.path.join(DST, vid + ".json"), "w").write(txt)
    os.makedirs(DST_V3, exist_ok=True)
    open(os.path.join(DST_V3, vid + ".json"), "w").write(txt)
    return vid, len(issues), n, ("漏%d已补" % len(missing)) if missing else "ok"

def main(only=None, workers=3, force=False):
    files = sorted(glob.glob(os.path.join(OUT, "*.json")))
    if only:
        files = [f for f in files if os.path.basename(f)[:-5] in only]
    if not force:
        files = [f for f in files
                 if not os.path.exists(os.path.join(DST, os.path.basename(f)))]
    print("待处理 %d 条视频" % len(files))
    done = 0
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(one, p): p for p in files}
        for f in cf.as_completed(futs):
            vid, ni, no, msg = f.result()
            done += 1
            print("[%2d/%2d] %-14s %2d条观点 → %2d个议题  %s" % (
                done, len(files), vid, no, ni, msg))

if __name__ == "__main__":
    args = sys.argv[1:]
    w, only, i, force = 3, [], 0, False
    while i < len(args):
        a = args[i]
        if a == "--force":
            force = True
            i += 1
            continue
        if a == "-w" and i + 1 < len(args):
            w = int(args[i + 1])
            i += 2
            continue
        if a.startswith("-w") and len(a) > 2:
            w = int(a[2:])
            i += 1
            continue
        only.append(a)
        i += 1
    main(only or None, w, force)
