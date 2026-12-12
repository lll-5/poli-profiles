import hashlib
import json
import os
import sys

from config import PEOPLE, SEMI_FIELDS, STATIC_FIELDS, WIKI_DIR
from llm import ask_json
from wiki_parse import award_subpages, page_url, parse_html

KEY = {
    "name": ["born", "is a", "is an"],
    "aliases": ["also known as", "nickname", "native name", "transliterat", "俄语", "原名"],
    "gender": ["he is", "she is", "male", "female"],
    "birth_date": ["born", "birth"],
    "native_place": ["born", "native", "hometown"],
    "birth_place": ["born", "birth"],
    "nationality": ["citizen", "nationality", "passport"],
    "ethnicity": ["ethnic", "ancestry", "origin", "descent"],
    "religion": ["religio", "orthodox", "church", "faith", "baptis", "practising"],
    "education_experiences": ["educat", "graduat", "universit", "institut", "degree", "faculty", "school"],
    "social_relations": ["married", "wife", "husband", "spouse", "daughter", "son", "father", "mother", "family"],
    "occupation_experiences": ["president", "prime minister", "minister", "director", "served as", "appointed"],
    "identity_occupation": ["president", "prime minister", "minister", "chancellor", "governor", "mayor", "sultan", "secretary general", "chief", "speaker", "leader"],
    "awards_works": ["award", "honour", "honor", "order of", "medal", "prize", "laureate", "recipient"],
    "ideology": ["ideolog", "political views", "authoritarian", "conservat", "liberal", "nationalis", "statis"],
}

F = {
    "name": '{"value": "full name in English"}',
    "aliases": '{"value": ["alias1", "alias2"]}',
    "gender": '{"value": "male or female"}',
    "birth_date": '{"value": "YYYY-MM-DD or YYYY"}',
    "native_place": '{"value": "native place"}',
    "birth_place": '{"value": "birth place"}',
    "nationality": '{"value": "nationality"}',
    "ethnicity": '{"value": "ethnicity"}',
    "religion": '{"value": "religion"}',
    "education_experiences": '{"value": [{"time_range": "", "organization_name": "", "education_level": "", "enrollment_status": "", "major_or_field": "", "concurrent": "", "notes": ""}]}',
    "social_relations": '{"value": [{"relation": "", "full_name": "", "notes": ""}]}',
    "occupation_experiences": '{"value": [{"time_range": "", "organization_name": "", "position_title": "", "concurrent": "", "organization_type": "", "notes": ""}]}',
    "identity_occupation": '{"value": "current official position / title, e.g. President of ..."}',
    "awards_works": '{"value": [{"time": "", "type": "", "name": "", "notes": ""}]}',
    "ideology": '{"value": {"label": "", "description": ""}}',
}

SYSTEM = ("You extract exactly one field from encyclopedic text into strict JSON. "
          "Output one JSON object and nothing else. "
          "If the text does not state it, output {\"value\": null}. "
          "Never infer, never use outside knowledge. Write in English. "
          "Format rules: gender is 'Male' or 'Female'; birth_date is 'YYYY.MM.DD' or 'YYYY'; "
          "native_place and birth_place are ordered from large to small - 'Country, Province/State, City' - "
          "joined by commas; time_range is 'YYYY.MM-YYYY.MM' ('Present' when ongoing); "
          "notes is one short sentence that explains the entry (what it was, or what came of it). "
          "Lists: include every distinct item explicitly stated in the text, up to 30 items; "
          "evidence text at most 40 characters.")

TEMPLATE = """Person: {name}

[Infobox]
{infobox}

[Article excerpt]
{body}

Target field: {field}
Return exactly this shape, filling real values and adding "evidence" (<=40 chars copied from the text) inside each item:
{schema}

JSON only."""


MERGE_SYSTEM = (
    "You merge one encyclopedic field that was extracted twice from the same Wikipedia article at "
    "different times. Both JSON values describe the same person. Output one JSON object and nothing else. "
    "Rules: (1) If a NEW item states the same fact as an OLD item, it is the same fact: keep one entry only, "
    "using whichever version carries more detail. (2) Keep every OLD item that NEW does not restate. "
    "(3) Add a NEW item only when it is a genuinely new fact, not a rewording of an existing one. "
    "(4) If NEW contradicts OLD about the same fact, keep the NEW version. (5) Never invent items absent "
    "from both inputs. (6) Two items are the same fact only when the same named entity and the same role or "
    "time coincide; different people or different organisations must stay separate entries even when the "
    "relation type is identical, and names must be copied verbatim, never combined or shortened. "
    "(7) The output must match the given schema exactly; do not add status or diff fields. "
    "Write in English."
)

MERGE_TEMPLATE = """Person: {name}
Field: {field}

[Schema]
{schema}

[OLD value]
{old}

[NEW value]
{new}

Return exactly this shape:
{{"value": <merged value matching schema>, "added": <count of items only in NEW, integer>, "updated": <count of items replaced by NEW, integer>}}

JSON only."""


def paras(text):
    return [p.strip() for p in text.split("\n") if p.strip()]


def pick(ps, kws, budget=5000, tail_first=False, must=None):
    hits = [p for p in ps if any(k in p.lower() for k in kws)]
    if must:
        hits = [p for p in hits if must in p.lower()]
    if tail_first:
        hits = hits[::-1]
    sel = []
    n = 0
    for p in hits:
        if n + len(p) > budget:
            continue
        sel.append(p)
        n += len(p)
    if not sel:
        head = "\n".join(ps)[:budget // 2]
        tail = "\n".join(ps)[-(budget // 2):]
        return head + "\n...\n" + tail
    if tail_first:
        sel = sel[::-1]
    return "\n".join(sel)


def witness(src, lang, title, f):
    seg = ""
    if f != "aliases":
        must = None
        if f in ("awards_works", "ideology"):
            must = (title.split(" ")[-1] or "").lower() or None
        seg = pick(paras(parse_html(src)[1]), KEY.get(f, []),
                   budget=9000 if f == "awards_works" else 5000, must=must)
        if f == "awards_works":
            sub = award_subpages(src, lang)
            if sub:
                seg = sub + "\n" + seg
    return seg


def merge(name, f, old, new):
    user = MERGE_TEMPLATE.format(name=name, field=f, schema=F[f],
                                 old=json.dumps(old, ensure_ascii=False),
                                 new=json.dumps(new, ensure_ascii=False))
    obj, _ = ask_json(MERGE_SYSTEM, user, retries=1, temperature=0.1,
                      max_tokens=3600 if f == "awards_works" else 1400)
    if not obj:
        return None
    v = obj.get("value")
    if v in (None, "", [], {}, "null", "None"):
        return None
    return v, obj.get("added"), obj.get("updated")


def run(slug, lang):
    src = os.path.join(WIKI_DIR, "%s_%s.html" % (slug, lang))
    meta = src + ".meta.json"
    title = PEOPLE[slug][lang]
    if os.path.exists(meta):
        try:
            title = json.load(open(meta, encoding="utf-8")).get("title", title)
        except Exception:
            pass
    ib, body = parse_html(src)
    if not body:
        return None
    ps = paras(body)
    page_hash = hashlib.sha1(body.encode("utf-8")).hexdigest()
    print("paras=%d chars=%d" % (len(ps), len(body)), flush=True)
    path = os.path.join(WIKI_DIR, "%s_%s.parsed.json" % (slug, lang))
    fields = {}
    old_hash = None
    if os.path.exists(path):
        try:
            old = json.load(open(path, encoding="utf-8"))
            if isinstance(old.get("fields"), dict):
                fields = dict(old["fields"])
            old_hash = old.get("page_hash")
        except Exception:
            fields = {}
    changed = old_hash != page_hash or os.environ.get("WIKI_FORCE") == "1"
    ib_txt = json.dumps(ib, ensure_ascii=False)
    for f in list(STATIC_FIELDS) + list(SEMI_FIELDS):
        have = fields.get(f) or {}
        filled = have.get("value") not in (None, "", [], {}, "null", "None")
        if f in STATIC_FIELDS:
            if filled:
                continue
        elif filled and not changed:
            print("KEEP %s unchanged" % f, flush=True)
            continue
        seg = witness(src, lang, title, f)
        user = TEMPLATE.format(name=title, infobox=ib_txt, body=seg,
                                  field=f, schema=F[f])
        obj, _ = ask_json(SYSTEM, user, retries=1, temperature=0.2,
                          max_tokens=3600 if f == "awards_works" else 900)
        if not obj:
            print("MISS %s" % f, flush=True)
            continue
        v = obj.get("value")
        if v in (None, "", [], {}, "null", "None"):
            print("NULL %s" % f, flush=True)
            if f in STATIC_FIELDS:
                fields[f] = {"value": None, "evidence": None}
            continue
        if filled and f in SEMI_FIELDS and f != "identity_occupation":
            got = merge(title, f, have.get("value"), v)
            if not got:
                print("MERGE_FAIL %s keep old" % f, flush=True)
                continue
            m, added, updated = got
            fields[f] = {"value": m, "evidence": obj.get("evidence") or have.get("evidence")}
            print("MERGED %s added=%s updated=%s" % (f, added, updated), flush=True)
            continue
        fields[f] = {"value": v, "evidence": obj.get("evidence")}
        print("GOT %s" % f, flush=True)
    got = [k for k in (STATIC_FIELDS + SEMI_FIELDS) if (fields.get(k) or {}).get("value")]
    out = {"slug": slug, "lang": lang, "title": title, "page_hash": page_hash,
           "source_url": page_url(lang, title), "infobox": ib, "fields": fields}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("SAVED %s %s got=%d %s" % (slug, lang, len(got), ",".join(got)), flush=True)
    return out


if __name__ == "__main__":
    slug = sys.argv[1] if len(sys.argv) > 1 else "putin"
    lang = sys.argv[2] if len(sys.argv) > 2 else "en"
    run(slug, lang)
