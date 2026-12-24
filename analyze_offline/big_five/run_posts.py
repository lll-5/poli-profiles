"""X/Twitter 帖文的大五状态层分数判定。

与视频侧共用 big_five_definition 的五维定义，输出 schema 保持一致，
差别在于判定单元：一次调用读整帖，由模型自己切出若干"单一立场片段"，
每个片段给出五维分数。片段边界用原文锚点交代，代码核验覆盖率。
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from big_five_definition import DEFINITION

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "/data/lwn/workspace/dss/poli_searcher/推特采集交接_2026-12-21/data/x_posts_trump_6m_full.jsonl"
API = "http://127.0.0.1:11444/v1/chat/completions"
MODEL = "deepseek-70b"
OUT_DIR = os.path.join(HERE, "output", "post")
DIMS = ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]
SPEAKER = "Donald Trump"
MIN_COVERAGE = 0.85


ROLE = "Master of Big Five Personality Theory"

PROFILE = """- language: English
- description: You are a master of the Big Five personality theory, familiar with the specific meaning and characteristics of the five dimensions."""

ABILITIES = """1. You have professional knowledge of the Big Five personality theory
2. You have a strong ability to read political speech and social media writing
3. You are a psychology expert"""

SEGMENT_RULES = """1. Split the post into the smallest number of segments such that each segment expresses one coherent stance, claim, or emotional expression.
2. A short post is one single segment covering the whole text. Do not split sentences that only make sense together.
3. A long post that lists several topics (for example nominations, bills, media criticism, personal attacks) must be split by topic, one topic per segment.
4. Every segment must be marked with its boundary by quoting the original text:
   - start_anchor: the first 6-10 words of the segment, copied character for character
   - end_anchor: the last 6-10 words of the segment, copied character for character
   The two anchors together must locate the segment inside the post without ambiguity.
5. Segments must be in original order, must not overlap, and together must cover at least 85 percent of the post text. Do not skip paragraphs because they are hard to judge; if a paragraph carries no clear signal, still output it as a segment and set its scores to null.
6. Do not invent text. Anchors and quotes must exist in the post verbatim."""

SCORE_RULES = """1. Score is an integer from 0 to 100, where 50 is neutral.
2. 60-100: high level of the dimension; 40-60: neutral; 0-40: low level of the dimension.
3. Confidence is an integer from 0 to 100, reflecting how well the segment supports the score.
4. If the segment does not show clear high or low characteristics of the dimension, set score to null, confidence to a low value between 0 and 30, and evidence ids to "none".
5. The score must be an integer, never a decimal.
6. Judge only the words of the author himself. Ignore quoted speech of opponents or reporters inside the post; do not attribute it to the author.
7. The text after "analysis:" must be written in Simplified Chinese (简体中文), plain and natural, and may quote the English original with the Chinese meaning right after.
8. Do not output anything outside the JSON object."""

OUTPUT_FORMAT = """{
  "segments": [
    {
      "start_anchor": "...",
      "end_anchor": "...",
      "topic": "short topic label in Simplified Chinese",
      "viewpoint": "one sentence in Simplified Chinese summarizing the stance",
      "quote": "the segment text, verbatim from the post",
      "dims": {
        "openness":            {"score": 0-100 or null, "confidence": 0-100, "analysis": "中文理由", "evidence_ids": "1,2 or none"},
        "conscientiousness":   {"score": ..., "confidence": ..., "analysis": "...", "evidence_ids": "..."},
        "extraversion":        {"score": ..., "confidence": ..., "analysis": "...", "evidence_ids": "..."},
        "agreeableness":       {"score": ..., "confidence": ..., "analysis": "...", "evidence_ids": "..."},
        "neuroticism":         {"score": ..., "confidence": ..., "analysis": "...", "evidence_ids": "..."}
      }
    }
  ]
}"""


def build_prompt(post):
    defs = []
    for i, d in enumerate(DIMS, 1):
        defs.append("%d. The definition of %s:\n%s" % (i, d, DEFINITION[d].strip()))
    parts = [
        "## Role: [%s]" % ROLE,
        "",
        "## Profile:",
        PROFILE,
        "",
        "## Definition:",
        "The Big Five personality theory summarizes human personality into five dimensions. Their definitions:",
        "\n\n".join(defs),
        "",
        "## Goals:",
        "The input is one social media post written by %s. For each segment of the post, first summarize the contents that reflect the level of each of the five dimensions, then estimate a score from 0 to 100, a confidence from 0 to 100, and the supporting evidence for each dimension." % SPEAKER,
        "",
        "## SegmentRules:",
        SEGMENT_RULES,
        "",
        "## ScoreRules:",
        SCORE_RULES,
        "",
        "## Abilities:",
        ABILITIES,
        "",
        "## OutputFormat:",
        "Output one JSON object, no markdown fence, no explanation:",
        OUTPUT_FORMAT,
        "",
        "## Inputs:",
        "post_id: %s" % post["post_id"],
        "date: %s" % post.get("date", ""),
        "char_count: %d" % len(post["text"]),
        "text:",
        post["text"],
        "",
        "## Initialization:",
        "Read the post, split it into segments by [SegmentRules], and output the JSON object of [OutputFormat] for %s." % SPEAKER,
    ]
    return "\n".join(parts)


def load_posts(path):
    rows = []
    seen = set()
    empty = 0
    dup = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            text = (r.get("text") or "").strip()
            if not text:
                empty += 1
                continue
            key = re.sub(r"\s+", " ", text)
            if key in seen:
                dup += 1
                continue
            seen.add(key)
            rows.append({
                "post_id": str(r.get("post_id") or ""),
                "text": text,
                "date": str(r.get("created_at") or r.get("created_date") or "")[:10],
                "url": r.get("url") or "",
                "likes": r.get("likes"),
                "views": r.get("views"),
            })
    rows.sort(key=lambda x: x["date"])
    return rows, empty, dup


def is_linklike(text):
    t = (text or "").strip()
    if not t or " " in t:
        return False
    if re.match(r"^(https?://)?[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+$", t) is None:
        return False
    return ("." in t or "/" in t) and not re.search(r"[A-Z]{4,}", t)


def pick_pilot(rows, n):
    rows = [r for r in rows if not is_linklike(r["text"])]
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
            idx = rest[min(len(rest) - 1, k * step)]
            picked[idx] = "spread"
    out = [(rows[i], tag) for i, tag in picked.items()]
    out.sort(key=lambda x: x[0]["date"])
    return out[:n]


def call_api(prompt, max_tokens, timeout, retries=2):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
    }).encode("utf-8")
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                r = json.load(resp)
            msg = r["choices"][0]["message"]
            content = msg.get("content") or ""
            usage = r.get("usage") or {}
            finish = r["choices"][0].get("finish_reason")
            return content, usage, finish
        except Exception as e:
            last = e
            time.sleep(5 * (attempt + 1))
    raise last


def find_json(content):
    if not content:
        return None
    s = content.strip()
    s = re.sub(r"^```(?:json)?", "", s).strip()
    s = re.sub(r"```$", "", s).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(s[start:end + 1])
        except Exception:
            return None
    return None


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def validate(text, segs):
    """按锚点定位每个片段，返回 (覆盖率, 是否通过, 说明)。"""
    flat = norm(text)
    if not segs:
        return 0.0, False, "no segments"
    spans = []
    cursor = 0
    for i, sg in enumerate(segs):
        sa = norm(sg.get("start_anchor"))
        ea = norm(sg.get("end_anchor"))
        if not sa or not ea:
            return 0.0, False, "seg%d missing anchor" % i
        p = flat.find(sa, cursor)
        if p < 0:
            p = flat.find(sa)
        if p < 0:
            return 0.0, False, "seg%d start anchor not found" % i
        q = flat.find(ea, p)
        if q < 0:
            return 0.0, False, "seg%d end anchor not found" % i
        q += len(ea)
        if q <= p:
            return 0.0, False, "seg%d empty span" % i
        if spans and p < spans[-1][1]:
            return 0.0, False, "seg%d overlaps previous" % i
        spans.append((p, q))
        cursor = p
    covered = sum(b - a for a, b in spans)
    ratio = covered / max(len(flat), 1)
    ok = ratio >= MIN_COVERAGE
    note = "cov=%.2f" % ratio
    if not ok:
        note += " below %.2f" % MIN_COVERAGE
    return ratio, ok, note


def to_record(post, segs, tag):
    segs_out = []
    for sg in segs:
        quote = (sg.get("quote") or "").strip()
        sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", quote) if x.strip()]
        dims = {}
        for d in DIMS:
            v = (sg.get("dims") or {}).get(d) or {}
            dims[d] = {
                "score": v.get("score"),
                "confidence": v.get("confidence"),
                "analysis": v.get("analysis") or "",
                "evidence_ids": v.get("evidence_ids"),
            }
        segs_out.append({
            "post_id": post["post_id"],
            "title": "",
            "date": post["date"],
            "channel": "X",
            "webpage_url": post["url"],
            "topic": sg.get("topic") or "",
            "viewpoint": sg.get("viewpoint") or "",
            "quote": quote,
            "utterances": sents,
            "utterance_ids": list(range(1, len(sents) + 1)),
            "seg_tag": tag,
            "dimensions": dims,
        })
    return segs_out


def work(item, max_tokens, timeout, out_path, idx, total):
    post, tag = item
    t0 = time.time()
    prompt = build_prompt(post)
    try:
        content, usage, finish = call_api(prompt, max_tokens, timeout)
    except Exception as e:
        print("[%d/%d] %s FAIL %s" % (idx, total, post["post_id"], e), flush=True)
        return None
    dt = time.time() - t0
    data = find_json(content)
    if not data:
        print("[%d/%d] %s json_fail finish=%s out=%s chars=%d %.0fs" % (
            idx, total, post["post_id"], finish, usage.get("completion_tokens"),
            len(post["text"]), dt), flush=True)
        with open(os.path.join(OUT_DIR, "pilot_raw.log"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"post_id": post["post_id"], "finish": finish, "raw": content}, ensure_ascii=False) + "\n")
        return None
    segs = data.get("segments") or []
    ratio, ok, note = validate(post["text"], segs)
    recs = to_record(post, segs, tag) if segs else []
    line = "[%d/%d] %s %-8s chars=%4d seg=%d %s out_tok=%s %.0fs %s" % (
        idx, total, post["post_id"], tag, len(post["text"]), len(segs), note,
        usage.get("completion_tokens"), dt, "OK" if ok else "REJECT")
    print(line, flush=True)
    with open(out_path, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "post_id": post["post_id"], "tag": tag, "date": post["date"],
            "chars": len(post["text"]), "segments": len(segs),
            "coverage": round(ratio, 3), "accepted": ok, "finish": finish,
            "out_tokens": usage.get("completion_tokens"), "seconds": round(dt, 1),
            "records": recs,
        }, ensure_ascii=False) + "\n")
        f.flush()
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", type=int, default=0, help="试点条数，0 表示全量")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-tokens", type=int, default=6000)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--dry-run", action="store_true", help="只打印选样和提示词长度，不调用模型")
    args = ap.parse_args()

    rows, empty, dup = load_posts(SRC)
    print("源文件 %d 行 -> 有效 %d 条（空文本 %d，重复 %d）" % (len(rows) + empty + dup, len(rows), empty, dup))

    items = pick_pilot(rows, args.pilot) if args.pilot > 0 else [(r, "all") for r in rows]
    print("本次 %d 条，workers=%d，max_tokens=%d" % (len(items), args.workers, args.max_tokens))

    if args.dry_run:
        total_chars = 0
        for i, (p, tag) in enumerate(items, 1):
            pr = build_prompt(p)
            total_chars += len(pr)
            print("  %2d %-8s %s chars=%4d prompt_chars=%5d  %s" % (
                i, tag, p["post_id"], len(p["text"]), len(pr), p["text"][:50].replace("\n", " ")))
        print("提示词合计 %d 字符，按 4 字符/token 约 %d token" % (total_chars, total_chars // 4))
        return

    os.makedirs(OUT_DIR, exist_ok=True)
    name = "pilot_%d.jsonl" % len(items) if args.pilot else "x_posts_score.jsonl"
    out_path = os.path.join(OUT_DIR, name)
    if os.path.exists(out_path):
        os.remove(out_path)
    t0 = time.time()
    ok_n = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(work, it, args.max_tokens, args.timeout, out_path, i + 1, len(items))
                for i, it in enumerate(items)]
        for f in futs:
            try:
                if f.result():
                    ok_n += 1
            except Exception as e:
                print("worker error:", e, flush=True)
    dt = time.time() - t0
    print("完成 %d/%d 通过，用时 %.1f 分钟，结果 %s" % (ok_n, len(items), dt / 60, out_path))


if __name__ == "__main__":
    main()
