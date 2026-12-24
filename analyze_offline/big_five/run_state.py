import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from big_five_definition import DIMENSIONS
from big_five_prompt import build_prompt

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "output")
MANIFEST = os.path.join(OUT_DIR, "trump_apec_clips.json")
RESULT = os.path.join(OUT_DIR, "trump_apec_state.jsonl")

MODEL_URL = "http://127.0.0.1:11444/v1/chat/completions"
MODEL_NAME = "deepseek-70b"
TEMPERATURE = 0.2
MAX_TOKENS = 2400
RETRY_TOKENS = 4000
TIMEOUT = 900
SPEAKER = "Donald Trump"

LEVEL_PAT = re.compile(r"\b(high|low|uncertain)\b", re.I)
ID_PAT = re.compile(r"utterance\s*ids?\s*[:：]\s*(.*)", re.I)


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


def parse_dim(text):
    level = "uncertain"
    m = LEVEL_PAT.search(text)
    if m:
        level = m.group(1).lower()
        if level not in ("high", "low", "uncertain"):
            level = "uncertain"
    idm = ID_PAT.search(text)
    utt_ids = idm.group(1).strip() if idm else ""
    analysis = text.strip()
    return {"level": level, "analysis": analysis, "utterance_ids": utt_ids}


def build_dialogue(clip):
    lines = clip["lines"]
    body = "\n".join(f"UTT {i + 1}: {x}" for i, x in enumerate(lines))
    if clip.get("quote"):
        body += f"\n\nKey quote: {clip['quote']}"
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
        "utterances": clip["lines"],
        "dimensions": dimensions,
    }


def done_keys():
    keys = set()
    if os.path.exists(RESULT):
        for line in open(RESULT, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
                keys.add((d["video_id"], d.get("topic", ""), d.get("quote", "")))
            except Exception:
                pass
    return keys


def main():
    ap = __import__("argparse").ArgumentParser()
    ap.add_argument("-n", type=int, default=0, help="只跑前 N 条")
    ap.add_argument("-w", "--workers", type=int, default=2, help="并发 clip 数")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    clips = manifest["clips"]
    if a.n:
        clips = clips[:a.n]

    done = set() if a.force else done_keys()
    todo = [c for c in clips if (c["video_id"], c.get("topic", ""), c.get("quote", "")) not in done]
    os.makedirs(OUT_DIR, exist_ok=True)
    fout = open(RESULT, "a", encoding="utf-8")
    lock = threading.Lock()
    print(f"todo: {len(todo)} clips, workers={a.workers}", flush=True)

    def worker(clip, idx):
        print(f"[{idx}/{len(todo)}] {clip['video_id']} | {clip.get('topic', '')}", flush=True)
        record = run_clip(clip)
        with lock:
            fout.write(json.dumps(record, ensure_ascii=False) + "\n")
            fout.flush()
        for dim, res in record["dimensions"].items():
            print(f"    {dim}: {res['level']}", flush=True)
        return record

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(worker, c, i): c for i, c in enumerate(todo, 1)}
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                print("  ERROR:", e, flush=True)

    fout.close()
    print("done ->", RESULT)


if __name__ == "__main__":
    main()
