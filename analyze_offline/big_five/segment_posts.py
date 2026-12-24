"""把 X 帖文切成"单一立场片段"，产出与视频侧同构的判定清单。

输出 output/post/x_posts_clips.jsonl，字段与 analyse_offline/video 的 clip 清单一致
（video_id 放 post_id），因此可以直接交给 run_score.py 判定，提示词与评分口径完全复用。
"""

import argparse
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "output", "post")
SRC = "/data/lwn/workspace/dss/poli_searcher/推特采集交接_2026-12-21/data/x_posts_trump_6m_full.jsonl"

MODEL_URL = "http://127.0.0.1:11444/v1/chat/completions"
MODEL_NAME = "deepseek-70b"
TEMPERATURE = 0.2
MAX_TOKENS = 3000
TIMEOUT = 900

SHORT_CHARS = 600      # 不超过此长度且无换行的帖子直接整篇作一段，不调模型
MIN_COVERAGE = 0.85
LONG_CHECK = 1200      # 超过此长度的帖子只切出 1 段视为失败
HARD_CHUNK = 900       # 规则兜底时单段字符上限

SPEAKER = "Donald Trump"   # 被切分帖文的作者，可用 --speaker 或 --slug 覆盖


SEG_PROMPT = """## Role: [Text Segmentation Assistant]

## Task:
The input is one social media post written by @@SPEAKER@@. Split it into the smallest number of segments such that each segment expresses one coherent stance, claim, or emotional expression. Do not score anything.

## Rules:
1. A short post is one single segment covering the whole text. Never split sentences that only make sense together.
2. A long post that covers several topics (for example nominations, bills, media criticism, personal attacks) must be split by topic, one topic per segment.
3. Each segment must carry its boundary by quoting the original text:
   - start_anchor: the first 6-10 words of the segment, copied character for character
   - end_anchor: the last 6-10 words of the segment, copied character for character
4. Segments must be in original order, must not overlap, and together must cover at least 85 percent of the post text. Do not skip paragraphs because they look unimportant.
5. Do not invent text. Anchors must exist in the post verbatim.
6. topic and viewpoint must be written in Simplified Chinese. topic is a short label, viewpoint is one sentence.

## OutputFormat:
Output one JSON object, no markdown fence, no explanation:
{"segments":[{"start_anchor":"...","end_anchor":"...","topic":"中文短语","viewpoint":"中文一句话"}]}

## Inputs:
post_id: @@POST@@
char_count: @@CHARS@@
text:
@@TEXT@@

## Initialization:
Split the post by [Rules] and output the JSON object of [OutputFormat]."""


def is_linklike(t):
    t = (t or "").strip()
    if not t or " " in t:
        return False
    if re.match(r"^(https?://)?[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+$", t) is None:
        return False
    return ("." in t or "/" in t) and not re.search(r"[A-Z]{4,}", t)


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


ELLIPSIS = re.compile(r"\[\s*(\.\.\.|…)\s*\]|…|\.\.\.|\[…?\]")
PUNCT_MAP = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
             "\u2014": "-", "\u2013": "-", "\u2026": "", "\u00a0": " "}


def loose_map(flat):
    """生成只保留字母数字的宽松串，并把宽松下标映射回 flat 下标。"""
    chars, idx = [], []
    for i, ch in enumerate(flat):
        ch = PUNCT_MAP.get(ch, ch).lower()
        if ch.isalnum() or ch == " ":
            chars.append(ch)
            idx.append(i)
    return "".join(chars), idx


def find_anchor(flat, loose, idxmap, anchor, start_from):
    """先精确匹配，再宽松匹配（忽略标点与大小写），返回 flat 上的 [start,end)。"""
    p = flat.find(anchor, start_from)
    if p >= 0:
        return p, p + len(anchor)
    la = "".join(c for c in (PUNCT_MAP.get(x, x).lower() for x in anchor) if c.isalnum() or c == " ")
    la = re.sub(r"\s+", " ", la).strip()
    if not la:
        return None
    i = loose.find(la)
    while i >= 0:
        s = idxmap[i]
        if s >= start_from:
            e = idxmap[min(i + len(la) - 1, len(idxmap) - 1)] + 1
            return s, e
        i = loose.find(la, i + 1)
    return None


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [p.strip() for p in parts if p.strip()]


def load_posts(path):
    rows, seen = [], set()
    empty = dup = link = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            text = (r.get("text") or "").strip()
            if not text:
                empty += 1
                continue
            key = norm(text)
            if key in seen:
                dup += 1
                continue
            seen.add(key)
            if is_linklike(text):
                link += 1
                continue
            rows.append({
                "post_id": str(r.get("post_id") or ""),
                "text": text,
                "date": str(r.get("created_at") or r.get("created_date") or "")[:10],
                "url": r.get("url") or "",
            })
    rows.sort(key=lambda x: (x["date"], x["post_id"]))
    print("源 %d 行 -> 可用 %d 条（空 %d，重复 %d，纯链接 %d）" % (
        len(rows) + empty + dup + link, len(rows), empty, dup, link))
    return rows


def chat(prompt, retries=3, max_tokens=MAX_TOKENS):
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": TEMPERATURE,
        "max_tokens": max_tokens,
        "stream": False,
    }
    last = None
    for attempt in range(retries):
        try:
            r = requests.post(MODEL_URL, json=payload, timeout=TIMEOUT)
            r.raise_for_status()
            msg = r.json()["choices"][0]["message"]
            return msg.get("content") or ""
        except Exception as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("切分调用失败: %s" % last)


def parse_json(content):
    if not content:
        return None
    s = re.sub(r"^```(?:json)?", "", content.strip()).strip()
    s = re.sub(r"```$", "", s).strip()
    for cand in (s, s[s.find("{"):s.rfind("}") + 1] if "{" in s else ""):
        if not cand:
            continue
        try:
            return json.loads(cand)
        except ValueError:
            continue
    return None


def locate(text, segs):
    """按锚点定位片段，返回 [(start,end,topic,viewpoint)] 与说明。

    三道闸：锚点能对上（含宽松匹配）、引句不许压缩、锚点跨度不能远大于引句长度。
    """
    flat = norm(text)
    loose, idxmap = loose_map(flat)
    out, cursor = [], 0
    for i, sg in enumerate(segs):
        sa, ea = norm(sg.get("start_anchor")), norm(sg.get("end_anchor"))
        quote = norm(sg.get("quote"))
        if not sa or not ea:
            return None, "seg%d 缺锚点" % i
        if quote and ELLIPSIS.search(quote):
            return None, "seg%d 引句含省略号" % i
        sp = find_anchor(flat, loose, idxmap, sa, cursor)
        if sp is None:
            return None, "seg%d 起始锚点对不上" % i
        ep = find_anchor(flat, loose, idxmap, ea, sp[0])
        if ep is None:
            return None, "seg%d 结束锚点对不上" % i
        p, q = sp[0], ep[1]
        if q <= p:
            return None, "seg%d 跨度为空" % i
        if out and p < out[-1][1]:
            return None, "seg%d 与前段重叠" % i
        if quote:
            ratio = (q - p) / max(len(quote), 1)
            if ratio < 0.5 or ratio > 2.0:
                return None, "seg%d 锚点跨度是引句的 %.1f 倍" % (i, ratio)
        out.append((p, q, sg.get("topic") or "", sg.get("viewpoint") or ""))
        cursor = p
    covered = sum(b - a for a, b, _, _ in out)
    ratio = covered / max(len(flat), 1)
    if ratio < MIN_COVERAGE:
        return None, "覆盖率 %.2f 低于 %.2f" % (ratio, MIN_COVERAGE)
    return out, round(ratio, 4)


def rule_split(text):
    """兜底：按空行切，超长再按句子硬切。"""
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
    if not chunks:
        chunks = [text.strip()]
    out = []
    for c in chunks:
        if len(c) <= HARD_CHUNK:
            out.append(c)
            continue
        buf = ""
        for s in sentences(c):
            if len(buf) + len(s) + 1 > HARD_CHUNK and buf:
                out.append(buf.strip())
                buf = s
            else:
                buf = (buf + " " + s).strip()
        if buf.strip():
            out.append(buf.strip())
    return [norm(c) for c in out if norm(c)]


def make_segments(post, segs, coverage, via, warning=""):
    recs = []
    for i, (a, b, topic, viewpoint) in enumerate(segs, 1):
        flat = norm(post["text"])
        quote = flat[a:b].strip()
        recs.append({
            "video_id": post["post_id"],
            "title": "",
            "date": post["date"],
            "channel": "X",
            "webpage_url": post["url"],
            "topic": topic or "未命名议题",
            "viewpoint": viewpoint or "",
            "quote": quote,
            "utterances": sentences(quote) or [quote],
            "seg_index": i,
            "seg_total": len(segs),
            "seg_via": via,
            "coverage": coverage,
            "seg_warning": warning,
        })
    return recs


def short_topic(flat):
    t = re.sub(r"https?://\S+", "", flat)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return "纯链接或媒体帖（无文字）"
    return t[:40] + ("…" if len(t) > 40 else "")


META_PROMPT = """## Role: [Stance Summarizer]

## Task:
Read one social media post written by @@SPEAKER@@ and state its concrete topic and stance.

## Rules:
1. topic: a short Simplified Chinese label, at most 12 characters, naming the concrete subject (for example 马里兰州提前投票, 表彰救人青年, 抨击某媒体). Never write empty labels like 整帖 or 一段发言.
2. viewpoint: one Simplified Chinese sentence stating what @@SPEAKER@@ asserts, demands, or urges in this post. It must be grounded in the text, not a generic description of the post's shape.
3. If the post has no usable words (only a link, only media, or a bare greeting), set topic to 纯链接或媒体帖 or 简短问候, and viewpoint to 无实质可分析文字.
4. Base everything on the text below only. Do not invent names, numbers or events.

## OutputFormat:
Output one JSON object, no markdown fence, no explanation:
{"topic":"中文短语","viewpoint":"中文一句话"}

## Inputs:
text:
@@TEXT@@

## Initialization:
Output the JSON object of [OutputFormat]."""


def short_meta(text, fallback_topic=""):
    """短帖也要求模型给出真实议题与立场，失败才退回正文截断。"""
    raw = ""
    for attempt in range(2):
        try:
            raw = chat(META_PROMPT.replace("@@SPEAKER@@", SPEAKER).replace("@@TEXT@@", text), max_tokens=1500)
        except RuntimeError:
            raw = ""
            continue
        data = parse_json(raw)
        if isinstance(data, dict):
            topic = str(data.get("topic") or "").strip()
            viewpoint = str(data.get("viewpoint") or "").strip()
            if topic and viewpoint and topic not in ("未命名议题", "整帖"):
                return topic, viewpoint
    return (fallback_topic or "未命名议题"), ""


def whole_post_segment(post):
    flat = norm(post["text"])
    topic, viewpoint = short_meta(flat, short_topic(flat))
    return [(0, len(flat), topic, viewpoint)]


def try_llm(post, extra=""):
    prompt = (SEG_PROMPT
              .replace("@@SPEAKER@@", SPEAKER)
              .replace("@@POST@@", post["post_id"])
              .replace("@@CHARS@@", str(len(post["text"])))
              .replace("@@TEXT@@", post["text"]) + extra)
    data = parse_json(chat(prompt))
    if not data or not isinstance(data.get("segments"), list) or not data["segments"]:
        return None, "返回无 segments"
    segs = data["segments"]
    if len(post["text"]) >= LONG_CHECK and len(segs) == 1:
        return None, "长帖只切了 1 段"
    located, note = locate(post["text"], segs)
    if not located:
        return None, note
    return located, note


def segment_one(post):
    text = post["text"]
    if len(text) <= SHORT_CHARS and "\n" not in text:
        return make_segments(post, whole_post_segment(post), 1.0, "short")

    reason = ""
    for attempt in range(2):
        extra = ""
        if attempt:
            extra = ("\n\n## Correction:\nThe previous answer was rejected: %s. "
                     "Split again. Every character of the post must belong to exactly one segment, "
                     "do not compress any paragraph, and never write [...] or … . "
                     "start_anchor and end_anchor must be copied exactly, including punctuation."
                     % reason)
        try:
            segs, note = try_llm(post, extra)
        except RuntimeError as e:
            print("  %s 调用失败：%s" % (post["post_id"], e), flush=True)
            segs, note = None, "调用失败"
        if segs:
            return make_segments(post, segs, note, "llm")
        reason = note

    flat = norm(text)
    chunks = rule_split(text)
    spans, cursor = [], 0
    for c in chunks:
        p = flat.find(c, cursor)
        if p < 0:
            p = cursor
        q = min(len(flat), p + len(c))
        spans.append((p, q, "", ""))
        cursor = q
    covered = sum(q - p for p, q, _, _ in spans)
    cov = round(covered / max(len(flat), 1), 4)
    return make_segments(post, spans, cov, "rule", warning="rule_fallback: %s" % reason)


def pick_pilot(rows, n):
    """分层抽样：最短 5 条、最长 3 条、其余按索引均匀取，与试点口径一致。"""
    if n >= len(rows):
        return [(r, "all") for r in rows]
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]["text"]))
    picked = {}
    for i in order[:5]:
        picked[i] = "shortest"
    for i in order[-3:]:
        picked[i] = "longest"
    rest = [i for i in range(len(rows)) if i not in picked]
    need = n - len(picked)
    if need > 0 and rest:
        step = max(1, len(rest) // need)
        for k in range(need):
            picked[rest[min(len(rest) - 1, k * step)]] = "spread"
    out = [(rows[i], tag) for i, tag in picked.items()]
    out.sort(key=lambda x: x[0]["date"])
    return out[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", type=int, default=0, help="分层抽样 N 条试跑（最短5+最长3+均匀取）")
    ap.add_argument("--longest", type=int, default=0, help="只处理最长的 N 条，用于验证模型切分路径")
    ap.add_argument("--ids", default="", help="只处理指定的 post_id，逗号分隔")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=os.path.join(OUT_DIR, "x_posts_clips.jsonl"))
    ap.add_argument("--force", action="store_true", help="忽略已生成结果，全量重切")
    ap.add_argument("--speaker", default="", help="帖文作者的英文全名，写进提示词；不给则用 --slug 查档案")
    ap.add_argument("--slug", default="", help="按人物跑：自动解析英文名，并默认读 x_posts_<slug>_6m_full.jsonl")
    ap.add_argument("--src", default="", help="源 jsonl 路径，默认取 SRC 或按 slug 猜")
    a = ap.parse_args()

    global SPEAKER
    if a.speaker:
        SPEAKER = a.speaker
    elif a.slug:
        import sys
        sys.path.insert(0, BASE)
        from run_score import speaker_of
        SPEAKER = speaker_of(a.slug)

    src = a.src or SRC
    if a.slug and not a.src:
        guess = os.path.join(os.path.dirname(SRC), "x_posts_%s_6m_full.jsonl" % a.slug)
        if os.path.exists(guess):
            src = guess
    print("speaker=%s src=%s" % (SPEAKER, os.path.basename(src)), flush=True)

    posts = load_posts(src)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    if a.ids:
        want = {x.strip() for x in a.ids.split(",") if x.strip()}
        posts = [p for p in posts if p["post_id"] in want]
    if a.longest:
        posts = sorted(posts, key=lambda x: len(x["text"]), reverse=True)[:a.longest]
    if a.pilot:
        posts = [p for p, _ in pick_pilot(posts, a.pilot)]
    os.makedirs(OUT_DIR, exist_ok=True)

    done = set()
    if os.path.exists(a.out) and not a.force:
        for line in open(a.out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["video_id"])
            except Exception:
                pass
    todo = [p for p in posts if p["post_id"] not in done]
    print("待切 %d 条（已完成 %d），workers=%d" % (len(todo), len(done), a.workers), flush=True)

    lock = threading.Lock()
    fout = open(a.out, "a", encoding="utf-8")
    stat = {"llm": 0, "short": 0, "rule": 0, "seg": 0}

    def work(post, idx):
        t0 = time.time()
        recs = segment_one(post)
        with lock:
            for r in recs:
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            fout.flush()
            stat[recs[0]["seg_via"]] += 1
            stat["seg"] += len(recs)
        print("[%d/%d] %s chars=%4d seg=%d via=%s %.0fs" % (
            idx, len(todo), post["post_id"], len(post["text"]),
            len(recs), recs[0]["seg_via"], time.time() - t0), flush=True)

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(work, p, i) for i, p in enumerate(todo, 1)]
        for f in futs:
            try:
                f.result()
            except Exception as e:
                print("  ERROR:", e, flush=True)
    fout.close()
    print("完成：%d 条帖子 -> %d 个片段（模型切 %d / 短帖 %d / 规则兜底 %d）" % (
        len(todo), stat["seg"], stat["llm"], stat["short"], stat["rule"]))
    print("清单 ->", a.out)


if __name__ == "__main__":
    main()
