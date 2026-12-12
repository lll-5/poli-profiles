import re

import config

TIME_RE = re.compile(
    r"(\d+):(\d{2}):(\d{2})[.,](\d{1,3})\s*-->\s*(\d+):(\d{2}):(\d{2})[.,](\d{1,3})")

def _sec(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000.0

def parse_cues(path):
    cues = []
    try:
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return cues
    i = 0
    while i < len(lines):
        m = TIME_RE.search(lines[i])
        if not m:
            i += 1
            continue
        st = _sec(*m.group(1, 2, 3, 4))
        en = _sec(*m.group(5, 6, 7, 8))
        j = i + 1
        buf = []
        while j < len(lines) and lines[j].strip():
            buf.append(re.sub(r"<[^>]+>", "", lines[j]).strip())
            j += 1
        txt = " ".join(x for x in buf if x)
        if txt:
            cues.append((st, en, txt))
        i = j + 1
    cues.sort(key=lambda c: c[0])
    return cues

def _dedup_append(acc_words, new_words):
    if not acc_words:
        return list(new_words)
    top = min(len(acc_words), len(new_words), 12)
    for k in range(top, 0, -1):
        if acc_words[-k:] == new_words[:k]:
            return new_words[k:]
    return list(new_words)

def build_slices(path, slice_sec=None, min_words=None):
    slice_sec = slice_sec or config.SLICE_SEC
    min_words = config.MIN_SLICE_WORDS if min_words is None else min_words

    cues = parse_cues(path)
    if not cues:
        return []

    acc = []
    timeline = []
    for st, en, txt in cues:
        toks = txt.replace(">>", " ").split()
        new = _dedup_append(acc, toks)
        acc.extend(new)
        if new:
            timeline.append((st, en, new))

    if not timeline:
        return []

    t0 = timeline[0][0]
    total_end = max(c[1] for c in cues)
    buckets = {}
    for st, en, toks in timeline:
        k = int((st - t0) // slice_sec)
        b = buckets.setdefault(k, {"words": [], "start": st, "end": en})
        b["words"].extend(toks)
        b["end"] = max(b["end"], en)

    out = []
    idx = 0
    for k in sorted(buckets):
        b = buckets[k]
        words = b["words"]
        if len(words) < min_words:
            continue
        idx += 1
        out.append({
            "idx": idx,
            "start": round(k * slice_sec + t0, 1),
            "end": round(min((k + 1) * slice_sec + t0, total_end), 1),
            "text": " ".join(words),
        })
    return out

def clock(sec):
    sec = int(max(0, sec))
    return "%02d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)
