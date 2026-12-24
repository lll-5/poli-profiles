import json, os, re, statistics

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "output")
SRC = os.path.join(OUT_DIR, "trump_state_merged.jsonl")
DST = os.path.join(OUT_DIR, "trump_state_clean.jsonl")

REPORTER_CALL = re.compile(
    r"(mr\.?\s*(president|secretary|speaker|governor|vice)|reporter|journalist|"
    r"excuse me|thank you|thanks|sir,?|ma'am)", re.I)
QUESTION_WORD = re.compile(
    r"^\s*(what|where|when|why|who|how|which|whose|whom|do|does|did|is|are|was|were|"
    r"can|could|will|would|should|have|has|isn't|aren't|didn't|don't|doesn't|wouldn't)\b", re.I)
SENT_END = re.compile(r"[.!?]$")
ARROW = re.compile(r"^\s*>>")


def reporter_segments(utterances):
    """返回应剔除的片段索引集合。"""
    drop = set()
    n = len(utterances)
    for i, u in enumerate(utterances):
        u = u.strip()
        if not u:
            continue
        if ARROW.match(u):
            drop.add(i)
            # >> 之后到句末的提问段一并剔除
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
        if SENT_END.search(u) or len(buf.split()) >= 12:
            merged.append(buf)
            buf = ""
    if buf:
        merged.append(buf)
    return merged


def clean(utterances):
    drop = reporter_segments(utterances)
    kept = [u for i, u in enumerate(utterances) if i not in drop]
    return kept, merge_fragments(kept)


def main():
    rows = [json.loads(x) for x in open(SRC, encoding="utf-8") if x.strip()]
    out = []
    dropped = 0
    orig = clean_n = merged_n = 0
    for r in rows:
        us = r.get("utterances", [])
        kept, merged = clean(us)
        orig += len(us); clean_n += len(kept); merged_n += len(merged)
        if not merged:
            dropped += 1
            continue
        nr = dict(r)
        nr["utterances"] = merged
        out.append(nr)

    with open(DST, "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    lens = [len(r["utterances"]) for r in out]
    words = [len(u.split()) for r in out for u in r["utterances"]]
    print(f"source clips: {len(rows)}  clean clips: {len(out)}  dropped(empty): {dropped}")
    print(f"utterances: orig {orig} -> after drop reporter {clean_n} -> after merge {merged_n}")
    print(f"lines/clip: median {statistics.median(lens)} mean {round(statistics.mean(lens),1)}")
    print(f"words/line: median {statistics.median(words)} mean {round(statistics.mean(words),1)}")
    print(f"-> {DST}")

    for r in out[:2]:
        print("=" * 60)
        print(r["video_id"], "|", r.get("topic", ""))
        for i, u in enumerate(r["utterances"], 1):
            print(f"  {i:2d}: {u}")


if __name__ == "__main__":
    main()
