import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subs

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BASE = os.path.dirname(_ROOT)
CRAWL = os.path.join(_BASE, "video_crawl", "output")
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_clips")

_VTT_RANK = {"en": 0, "whisper": 1, "en-var": 2}

def build_index():
    idx = {}
    for sd in sorted(glob.glob(os.path.join(CRAWL, "*", "subs"))):
        for p in sorted(glob.glob(os.path.join(sd, "*.vtt"))):
            b = os.path.basename(p)
            vid = b.split(".")[0]
            rest = b[len(vid) + 1:-4]
            if rest == "en":
                rank, lang = 0, "en"
            elif rest == "whisper":
                rank, lang = 1, "whisper"
            elif rest.startswith("en"):
                rank, lang = 2, rest
            else:
                rank, lang = 3, rest
            cur = idx.get(vid)
            if cur is None or rank < cur[0]:
                idx[vid] = (rank, p, lang)
    return idx

def cues_dedup(path):
    cues = subs.parse_cues(path)
    acc, out = [], []
    for st, en, txt in cues:
        toks = txt.replace(">>", " ").split()
        new = subs._dedup_append(acc, toks)
        acc.extend(new)
        if new:
            out.append((st, en, " ".join(new)))
    return out

def cut(cues, t0, t1):
    lines = []
    for st, en, txt in cues:
        if en < t0 or st > t1:
            continue
        lines.append({"t": subs.clock(st), "text": txt})
    return lines

def main(only=None):
    os.makedirs(DST, exist_ok=True)
    files = sorted(glob.glob(os.path.join(OUT, "*.json")))
    if only:
        files = [f for f in files if os.path.basename(f)[:-5] in only]

    total_clips = total_words = 0
    empty = []
    idx = build_index()
    print("字幕索引 %d 条" % len(idx))
    langs = {}
    for p in files:
        vid = os.path.basename(p)[:-5]
        hit = idx.get(vid)
        if not hit:
            empty.append((vid, "无任何字幕文件"))
            continue
        _rank, vtt, lang = hit
        langs[lang] = langs.get(lang, 0) + 1
        d = json.load(open(p))
        cues = cues_dedup(vtt)
        if not cues:
            empty.append((vid, "字幕为空"))
            continue

        clips = []
        for o in d.get("opinions", []):
            lines = cut(cues, o["start"], o["end"])
            text = " ".join(x["text"] for x in lines)
            clips.append({
                "opinion_id": o["id"],
                "start": o["start_clock"],
                "end": o["end_clock"],
                "seconds": o["seconds"],
                "category": o["category"],
                "topic": o["topic"],
                "viewpoint": o["viewpoint"],
                "lines": lines,
                "line_count": len(lines),
                "word_count": len(text.split()),
                "full_text": text,
            })
            total_words += len(text.split())

        result = {
            "video_id": vid,
            "title": d.get("title", ""),
            "channel": d.get("channel", ""),
            "date": d.get("upload_date", ""),
            "duration": d.get("duration"),
            "webpage_url": d.get("webpage_url", ""),
            "source_type": d.get("source_type"),
            "clip_count": len(clips),
            "sub_lang": lang,
            "clips": clips,
        }
        json.dump(result, open(os.path.join(DST, vid + ".json"), "w"),
                  ensure_ascii=False, indent=1)
        total_clips += len(clips)

    print("处理 %d 条视频，切出 %d 个片段，共 %d 词" % (
        len(files), total_clips, total_words))
    print("字幕语种分布:", dict(sorted(langs.items(), key=lambda kv: -kv[1])))
    if empty:
        print("跳过 %d 条:" % len(empty))
        for v, why in empty:
            print("   %s %s" % (v, why))

if __name__ == "__main__":
    main(sys.argv[1:] or None)
