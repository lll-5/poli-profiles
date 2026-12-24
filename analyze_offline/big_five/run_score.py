import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from big_five_definition import DIMENSIONS
from score_prompt import build_prompt, PROMPT_VERSION

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "output")
VID_DIR = os.path.join(OUT_DIR, "video")     # 视频侧：<slug>_clips.json / <slug>_clean_score.jsonl
POST_DIR = os.path.join(OUT_DIR, "post")     # X 帖子侧：clips.jsonl / score.jsonl
PROFILE_DIR = os.path.join(BASE, "..", "..", "web_v1", "data", "profiles")
DEFAULT_MANIFEST = os.path.join(VID_DIR, "trump_state_clean.jsonl")
DEFAULT_RESULT = os.path.join(VID_DIR, "trump_clean_score.jsonl")

MODEL_URL = "http://127.0.0.1:11444/v1/chat/completions"
MODEL_NAME = "deepseek-70b"
TEMPERATURE = 0.2
MAX_TOKENS = 2400
RETRY_TOKENS = 4000
TIMEOUT = 900
SPEAKER = "Donald Trump"


def speaker_of(slug):
    """从 web_v1 的人物档案取官方英文名，取不到就退回 slug。"""
    p = os.path.join(PROFILE_DIR, slug + ".json")
    if os.path.exists(p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            nm = d.get("official_name") or ((d.get("fields") or {}).get("name") or {}).get("value") or ""
            if nm:
                return nm
        except (OSError, ValueError):
            pass
    return slug.replace("_", " ").title()

SCORE_PAT = re.compile(r"\*{0,2}\s*score\s*[:：]\s*\*{0,2}\s*(null|\d{1,3})", re.I)
CONF_PAT = re.compile(r"\*{0,2}\s*confidence\s*[:：]\s*\*{0,2}\s*(null|\d{1,3})", re.I)
ID_PAT = re.compile(r"\*{0,2}\s*evidence\s*ids?\s*[:：]\s*\*{0,2}\s*(.*)", re.I)
ANALYSIS_PAT = re.compile(
    r"\*{0,2}\s*analysis\s*[:：]\s*\*{0,2}\s*(.*?)"
    r"(?=\n\s*[-*]?\s*\**\s*(?:score|confidence|evidence)\s*[:：]|\Z)",
    re.S | re.I,
)


def chat(prompt, max_tokens=MAX_TOKENS, retries=3):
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
            return msg.get("content") or "", msg.get("reasoning_content") or ""
        except Exception as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("模型调用失败: %s" % last)


def _to_int(token):
    if token is None:
        return None
    token = token.strip().lower()
    if token in ("null", "none", "n/a", "na", ""):
        return None
    m = re.search(r"\d{1,3}", token)
    if not m:
        return None
    return max(0, min(100, int(m.group())))


def parse_dim(text):
    sm = SCORE_PAT.search(text)
    cm = CONF_PAT.search(text)
    score = _to_int(sm.group(1)) if sm else None
    confidence = _to_int(cm.group(1)) if cm else None
    if confidence is None:
        confidence = 0
    idm = ID_PAT.search(text)
    evidence_ids = []
    if idm:
        evidence_ids = sorted({int(x) for x in re.findall(r"\d+", idm.group(1))})
    am = ANALYSIS_PAT.search(text)
    analysis = (am.group(1) if am else "").strip()
    analysis = re.sub(r"^[\-\*\s]+", "", analysis).strip()
    if not analysis:
        # 兜底：去掉 [Dialogue N] 标记和 score/confidence/evidence 行，剩下当理由
        analysis = re.sub(r"\[?\s*(?:dialogue|excerpt)\s*\d+\s*\]?", "", text, flags=re.I)
        analysis = re.sub(
            r"(?im)^\s*[-*]?\s*\**\s*(score|confidence|evidence\s*ids?)\s*[:：].*$", "", analysis
        )
        analysis = re.sub(r"(?i)^\s*[-*]?\s*\**\s*analysis\s*[:：]\s*", "", analysis.strip()).strip()
    invalid = ""
    if score is not None and not evidence_ids:
        # 有分无据：一律作废，避免模型凭先验知识给分
        score = None
        invalid = "invalid_no_evidence"
    return {
        "score": score,
        "confidence": confidence,
        "analysis": analysis,
        "evidence_ids": evidence_ids,
        "invalid": invalid,
    }


def build_dialogue(clip):
    lines = clip["utterances"] if "utterances" in clip else clip["lines"]
    head = ""
    if str(clip.get("channel", "")).strip().upper() == "X":
        # 帖文不是对话：把体裁如实告诉模型，评分规则（提示词模板）不动
        d = (clip.get("date") or "").strip()
        head = "[Written social-media post by %s%s, source: X]\n" % (
            SPEAKER, (", " + d) if d else "")
    body = head + "\n".join(f"UTT {i + 1}: {x}" for i, x in enumerate(lines))
    q = (clip.get("quote") or "").strip()
    # 只在 quote 是独立短引句、且没被 utterances 覆盖时补一行，避免同段内容发两遍
    if q and len(q) <= 200 and q not in " ".join(lines):
        body += f"\n\nKey quote: {q}"
    return body


def run_clip(clip):
    dialogue = build_dialogue(clip)
    dimensions = {}
    for dim in DIMENSIONS:
        prompt = build_prompt(dim, SPEAKER, dialogue)
        content, _ = chat(prompt)
        if not content:
            content, _ = chat(prompt, max_tokens=RETRY_TOKENS)
        dimensions[dim] = parse_dim(content)
    return {
        "video_id": clip["video_id"],
        "title": clip["title"],
        "date": clip.get("date", ""),
        "channel": clip.get("channel", ""),
        "webpage_url": clip.get("webpage_url", ""),
        "topic": clip.get("topic", ""),
        "viewpoint": clip.get("viewpoint", ""),
        "quote": clip.get("quote", ""),
        "utterances": clip.get("utterances", clip.get("lines", [])),
        "prompt_version": PROMPT_VERSION,
        "dimensions": dimensions,
    }


def done_keys(result_file):
    keys = set()
    if os.path.exists(result_file):
        for line in open(result_file, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
                keys.add((d["video_id"], d.get("quote", "")))
            except Exception:
                pass
    return keys


def main():
    global SPEAKER
    ap = __import__("argparse").ArgumentParser()
    ap.add_argument("-n", type=int, default=0, help="只跑前 N 条")
    ap.add_argument("-w", "--workers", type=int, default=2, help="并发 clip 数")
    ap.add_argument("--slug", default="", help="按人生成：读 <slug>_clips.json，写 <slug>_clean_score.jsonl")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--result", default=None)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    if a.slug:
        safe = re.sub(r"[^A-Za-z0-9_\-]", "", a.slug)
        if a.manifest is None:
            a.manifest = os.path.join(VID_DIR, safe + "_clips.json")
        if a.result is None:
            a.result = os.path.join(VID_DIR, safe + "_clean_score.jsonl")
        SPEAKER = speaker_of(safe)
    if a.manifest is None:
        a.manifest = DEFAULT_MANIFEST
    if a.result is None:
        a.result = DEFAULT_RESULT

    if not os.path.exists(a.manifest):
        raise SystemExit("清单不存在: %s（先跑 build_people.py --slug %s）" % (a.manifest, a.slug))
    print("speaker=%s manifest=%s" % (SPEAKER, os.path.basename(a.manifest)), flush=True)

    if a.manifest.endswith(".jsonl"):
        clips = [json.loads(x) for x in open(a.manifest, encoding="utf-8") if x.strip()]
    else:
        raw = json.load(open(a.manifest, encoding="utf-8"))
        clips = raw["clips"] if isinstance(raw, dict) else raw
    if a.n:
        clips = clips[:a.n]

    done = set() if a.force else done_keys(a.result)
    todo = [c for c in clips if (c["video_id"], c.get("quote", "")) not in done]
    os.makedirs(os.path.dirname(os.path.abspath(a.result)) or OUT_DIR, exist_ok=True)
    fout = open(a.result, "a", encoding="utf-8")
    lock = threading.Lock()
    print(f"manifest={os.path.basename(a.manifest)} result={os.path.basename(a.result)}", flush=True)
    print(f"todo: {len(todo)} clips, workers={a.workers}", flush=True)

    def worker(clip, idx):
        print(f"[{idx}/{len(todo)}] {clip['video_id']} | {clip.get('topic', '')}", flush=True)
        record = run_clip(clip)
        with lock:
            fout.write(json.dumps(record, ensure_ascii=False) + "\n")
            fout.flush()
        for dim, res in record["dimensions"].items():
            print(f"    {dim}: score={res['score']} conf={res['confidence']}", flush=True)
        return record

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(worker, c, i): c for i, c in enumerate(todo, 1)}
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                print("  ERROR:", e, flush=True)

    fout.close()
    print("done ->", a.result)


if __name__ == "__main__":
    main()
