import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
TYPICAL = os.path.join(BASE, "..", "video", "apec", "typical_clips_trump.json")
OUT_DIR = os.path.join(BASE, "output")
os.makedirs(OUT_DIR, exist_ok=True)

OTHER_TITLE = re.compile(
    r"Putin Press Conference|Putin Humiliates|Putin Addresses|Putin Delivers|Putin Slams|"
    r"Vladimir Putin Addresses|Russian President Addresses|Russia President Speech|"
    r"Carney|Sheinbaum|Anwar|Prabowo|Albanese|Takaichi|Xi-Putin|"
    r"Putin APEC Pitch", re.I)

MIXED_TITLE = re.compile(r"three-way meeting|trilateral|Trump, Xi|Speak at APEC 2026", re.I)

SKIP_VIDEOS = {"9WjGvO3-GM8", "GLoT4gNdcZI", "O2vAo7rCpys", "zvh11J-resg"}


def load_rows():
    d = json.load(open(TYPICAL, encoding="utf-8"))
    rows = d["trump"]
    pure, dropped = [], []
    for r in rows:
        vid = r["video_id"]
        title = r.get("title", "")
        if vid in SKIP_VIDEOS or OTHER_TITLE.search(title) or MIXED_TITLE.search(title):
            dropped.append((vid, title[:60]))
            continue
        lines = [x.get("text", "").strip() for x in r.get("lines", []) if x.get("text", "").strip()]
        if len(lines) < 2:
            dropped.append((vid, "too few lines"))
            continue
        pure.append({
            "video_id": vid,
            "title": title,
            "date": r.get("date", ""),
            "channel": r.get("channel", ""),
            "webpage_url": r.get("webpage_url", ""),
            "topic": r.get("topic", ""),
            "viewpoint": r.get("viewpoint", ""),
            "quote": r.get("quote", ""),
            "lines": lines,
        })
    return pure, dropped


def main():
    pure, dropped = load_rows()
    vids = sorted({r["video_id"] for r in pure})
    manifest = os.path.join(OUT_DIR, "trump_apec_clips.json")
    json.dump({"speaker": "Donald Trump", "video_count": len(vids), "clip_count": len(pure),
               "videos": vids, "clips": pure},
              open(manifest, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("pure clips:", len(pure), "videos:", len(vids))
    print("dropped:", len(dropped))
    for v, t in dropped:
        print("  drop", v, "|", t)


if __name__ == "__main__":
    main()
