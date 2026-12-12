import json
import os
_HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(os.path.dirname(_HERE))

PROFILES_DIR = "/data/lwn/workspace/poli_searcher/examples/output/profiles"

PERSON = os.environ.get("PERSON", "donald_trump")
SUBS_DIR = os.path.join(BASE, "video_crawl/output", PERSON, "subs")
VIDEOS_JSON = os.path.join(BASE, "video_crawl/output", PERSON, "videos.json")

def _page_slug(slug):
    try:
        stems = [f[:-5] for f in os.listdir(PROFILES_DIR) if f.endswith(".json")]
    except OSError:
        return slug
    if slug in stems:
        return slug
    tail = slug.split("_")[-1].lower()
    for s in stems:
        if s.lower() == tail or slug.lower().endswith("_" + s.lower()):
            return s
    return slug

def person_name(slug):
    p = os.path.join(PROFILES_DIR, _page_slug(slug) + ".json")
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception:
        return slug.replace("_", " ").title()
    return d.get("official_name") or d.get("name") or slug.replace("_", " ").title()

PERSON_NAME = person_name(PERSON)

OUT_DIR = os.path.join(_HERE, "out")

MODEL_URL = "http://127.0.0.1:11444/v1/chat/completions"
MODEL_NAME = "deepseek-70b"

SLICE_SEC = 20.0
MIN_SLICE_WORDS = 3

CHUNK_SLICES = 45
CHUNK_OVERLAP = 6
MAX_TOKENS = 2400
MAX_TOKENS_RETRY = 4000
TEMPERATURE = 0.2
CONCURRENCY = 3
TIMEOUT = 900

MERGE_GAP_SEC = 25.0
