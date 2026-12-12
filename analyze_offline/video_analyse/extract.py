import json
import os

import config
import llm
import prompts
import subs

CATS = {"军事", "外交", "经济", "国内政治", "安全", "其他"}

def _chunks(slices):
    n = len(slices)
    size = config.CHUNK_SLICES
    step = size - config.CHUNK_OVERLAP
    out = []
    i = 0
    while i < n:
        out.append(slices[i:i + size])
        if i + size >= n:
            break
        i += step
    return out

def _clean(raw, idx_min, idx_max):
    got = []
    for o in (raw or []):
        if not isinstance(o, dict):
            continue
        try:
            f, t = int(o.get("from")), int(o.get("to"))
        except (TypeError, ValueError):
            continue
        if f > t:
            f, t = t, f
        if f < idx_min or t > idx_max:
            continue
        vp = str(o.get("viewpoint") or "").strip()
        tp = str(o.get("topic") or "").strip()
        if not vp or not tp:
            continue
        cat = str(o.get("category") or "").strip()
        got.append({
            "from": f, "to": t,
            "category": cat if cat in CATS else "其他",
            "topic": tp[:40],
            "viewpoint": vp[:200],
            "quote": str(o.get("quote") or "").strip()[:300],
        })
    return got

def _sim(a, b):
    A, B = set(str(a or "")), set(str(b or ""))
    if not A or not B:
        return 0.0
    return len(A & B) / float(min(len(A), len(B)))

def _dedup(ops):
    ops = sorted(ops, key=lambda o: (o["from"], -(o["to"] - o["from"])))
    out = []
    for o in ops:
        hit = None
        for e in out:
            lo, hi = max(o["from"], e["from"]), min(o["to"], e["to"])
            if hi < lo:
                continue
            ov = (hi - lo + 1) / float(min(o["to"] - o["from"] + 1, e["to"] - e["from"] + 1))
            if ov >= 0.5 and _sim(o["topic"], e["topic"]) >= 0.3:
                hit = e
                break
        if hit is None:
            out.append(o)
            continue
        if (o["to"] - o["from"]) < (hit["to"] - hit["from"]):
            hit["from"], hit["to"] = o["from"], o["to"]
        if len(o["viewpoint"]) > len(hit["viewpoint"]):
            hit["topic"] = o["topic"]
            hit["viewpoint"] = o["viewpoint"]
            hit["quote"] = o["quote"]
    return out

def _merge_adjacent(ops, slices):
    if not ops:
        return ops
    ops = sorted(ops, key=lambda o: o["from"])
    out = [ops[0]]
    for o in ops[1:]:
        prev = out[-1]
        gap = slices[o["from"] - 1]["start"] - slices[prev["to"] - 1]["end"]
        span = slices[o["to"] - 1]["end"] - slices[prev["from"] - 1]["start"]
        if (o["category"] == prev["category"] and gap <= config.MERGE_GAP_SEC
                and span <= 180 and _sim(o["topic"], prev["topic"]) >= 0.5):
            prev["to"] = max(prev["to"], o["to"])
            if len(o["viewpoint"]) > len(prev["viewpoint"]):
                prev["viewpoint"] = o["viewpoint"]
                prev["quote"] = o["quote"]
        else:
            out.append(o)
    return out

def _trim(ops):
    ops = sorted(ops, key=lambda o: o["from"])
    for i in range(1, len(ops)):
        if ops[i]["from"] <= ops[i - 1]["to"]:
            ops[i]["from"] = ops[i - 1]["to"] + 1
    return [o for o in ops if o["to"] >= o["from"]]

def _clean_brief(b):
    if not isinstance(b, dict):
        return None
    acts = {"政策宣示", "事件回应", "攻击对手", "承诺施政", "仪式性发言", "无实质发言"}
    act = str(b.get("speech_act") or "").strip()
    summ = str(b.get("summary") or "").strip()
    if not summ:
        return None
    return {
        "speech_act": act if act in acts else "其他",
        "summary": summ[:200],
        "stance": str(b.get("stance") or "").strip()[:40],
    }

def merge_briefs(briefs):
    bs = [b for b in (briefs or []) if b and b.get("summary")]
    if not bs:
        return None
    uniq = []
    for b in bs:
        if b["summary"] not in [u["summary"] for u in uniq]:
            uniq.append(b)
    return {
        "speech_act": uniq[0]["speech_act"],
        "summary": "；".join(u["summary"] for u in uniq)[:400],
        "stance": uniq[0]["stance"],
        "chunks": len(uniq),
    }

def source_type(video):
    ch = (video.get("channel") or "").lower()
    t = (video.get("title") or "").lower()
    if any(k in ch for k in ("white house", "c-span", "donald j. trump")):
        return "official", 0.95
    live_kw = ("live", "full speech", "full video", "full event", "remarks at",
               "addresses", "keynote", "delivers remarks", "news conference",
               "speaks at", "speech", "press conference", "town hall", "rally")
    if any(k in t for k in live_kw):
        return "rebroadcast", 0.8
    return "media_edit", 0.4

def finalize(video, slices, raw_ops, chunk_total, briefs=None):
    ops = _trim(_merge_adjacent(_dedup(raw_ops), slices))
    src, conf = source_type(video)
    need_review = src != "official"

    result = []
    for k, o in enumerate(ops, 1):
        st = slices[o["from"] - 1]["start"]
        en = slices[o["to"] - 1]["end"]
        result.append({
            "id": k,
            "start": round(st, 1),
            "end": round(en, 1),
            "start_clock": subs.clock(st),
            "end_clock": subs.clock(en),
            "seconds": round(en - st, 1),
            "category": o["category"],
            "topic": o["topic"],
            "viewpoint": o["viewpoint"],
            "quote": o["quote"],
            "slice_from": o["from"],
            "slice_to": o["to"],
        })

    return {
        "video_id": video["video_id"],
        "title": video.get("title", ""),
        "channel": video.get("channel", ""),
        "upload_date": video.get("upload_date", ""),
        "duration": video.get("duration"),
        "view_count": video.get("view_count"),
        "webpage_url": video.get("webpage_url") or ("https://www.youtube.com/watch?v=" + video["video_id"]),
        "slice_count": len(slices),
        "chunk_count": chunk_total,
        "source_type": src,
        "attribution_confidence": conf,
        "needs_review": need_review,
        "opinion_count": len(result),
        "brief": merge_briefs(briefs),
        "opinions": result,
    }

def analyse(video, vtt_path, log=print):
    slices = subs.build_slices(vtt_path)
    if not slices:
        return {"video_id": video["video_id"], "opinions": [], "error": "无字幕内容"}
    chunks = _chunks(slices)
    total = len(chunks)
    log("   切片 %d，分 %d 块" % (len(slices), total))
    raw_ops, briefs = [], []
    for i, ch in enumerate(chunks, 1):
        ops, brief, err = run_chunk(ch, video.get("title", ""), i, total)
        if err:
            log("   第 %d 块失败: %s" % (i, err))
            continue
        raw_ops.extend(ops)
        if brief:
            briefs.append(brief)
        log("   第 %d/%d 块 → %d 条观点" % (i, total, len(ops)))
    return finalize(video, slices, raw_ops, total, briefs)

def run_chunk(ch, title, i, total):
    msgs = [
        {"role": "system", "content": prompts.system_for(config.PERSON_NAME)},
        {"role": "user", "content": prompts.build_user(ch, title, i, total,
                                                      config.PERSON_NAME)},
    ]
    try:
        r = llm.chat(msgs)
        data = llm.json_of(r["content"]) or llm.json_of(r["reasoning"])
        if data is None and r.get("finish") == "length":
            r = llm.chat(msgs, max_tokens=config.MAX_TOKENS_RETRY)
            data = llm.json_of(r["content"]) or llm.json_of(r["reasoning"])
        if data is None:
            return [], None, "JSON解析失败 finish=%s 长度=%d" % (
                r.get("finish"), len(r.get("content") or ""))
        ops = _clean(data.get("opinions"), ch[0]["idx"], ch[-1]["idx"])
        brief = _clean_brief(data.get("brief"))
        if brief is None and not ops:
            msgs2 = msgs + [{"role": "user", "content": (
                "你刚才的输出缺少 brief，这条素材将无法入库。请只输出 JSON，必须含 brief："
                "{\"brief\":{\"speech_act\":\"政策宣示|事件回应|攻击对手|承诺施政|仪式性发言|无实质发言\","
                "\"summary\":\"不超过60字\",\"stance\":\"不超过20字\"}}。"
                "不要省略 brief，即使没有观点也要填。")}]
            r2 = llm.chat(msgs2, max_tokens=config.MAX_TOKENS_RETRY)
            d2 = llm.json_of(r2["content"]) or llm.json_of(r2["reasoning"])
            if d2:
                b2 = _clean_brief(d2.get("brief"))
                if b2:
                    brief = b2
                o2 = _clean(d2.get("opinions"), ch[0]["idx"], ch[-1]["idx"])
                if o2:
                    ops = o2
        return ops, brief, None
    except Exception as e:
        return [], None, str(e)[:200]

def save(result):
    os.makedirs(config.OUT_DIR, exist_ok=True)
    path = os.path.join(config.OUT_DIR, result["video_id"] + ".json")
    json.dump(result, open(path, "w"), ensure_ascii=False, indent=1)
    return path
