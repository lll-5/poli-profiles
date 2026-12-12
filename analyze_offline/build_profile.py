import glob
import json
import os
import re
import sys
from datetime import datetime

from config import WIKI_DIR, DYN_DIR, PROFILE_DIR, PEOPLE, FIELD_ORDER, STATIC_FIELDS, SEMI_FIELDS, DYNAMIC_FIELDS


def load_wiki(slug):
    out = {}
    for lang in ("zh", "en"):
        p = os.path.join(WIKI_DIR, "%s_%s.parsed.json" % (slug, lang))
        if os.path.exists(p) and os.path.getsize(p) > 100:
            try:
                out[lang] = json.load(open(p, encoding="utf-8"))
            except Exception:
                pass
    return out


def en_name_variants(name):
    if not name:
        return None
    toks = [t for t in re.split(r"\s+", name.strip()) if t]
    out = []

    def add(x):
        x = x.strip(" ,.")
        if x and x not in out:
            out.append(x)

    add(name)
    if len(toks) >= 2:
        add(toks[0] + " " + toks[-1])
        if len(toks[-1]) >= 4:
            add(toks[-1])
    if len(toks) >= 3:
        add(" ".join(t[0] + "." for t in toks[:-1]) + " " + toks[-1])
    return out or None


def merge_wiki(pair):
    z = pair.get("en", {})
    e = pair.get("zh", {})
    fz = z.get("fields", {})
    fe = e.get("fields", {})
    res = {}
    for k in STATIC_FIELDS + SEMI_FIELDS:
        v = (fz.get(k) or {}).get("value")
        ev = (fz.get(k) or {}).get("evidence")
        u = z.get("source_url")
        if v in (None, "", [], {}):
            v = (fe.get(k) or {}).get("value")
            ev = (fe.get(k) or {}).get("evidence")
            u = e.get("source_url")
        res[k] = {"value": v, "source_url": u if v not in (None, "", [], {}) else None,
                  "evidence": ev}
        if k in ("education_experiences", "occupation_experiences", "social_relations", "awards_works"):
            if isinstance(res[k]["value"], list):
                res[k]["value"] = [normalize(k, x) for x in res[k]["value"] if isinstance(x, dict)] or None
    al = (fz.get("aliases") or {}).get("value")
    if al:
        res["aliases"] = {"value": al, "source_url": z.get("source_url"),
                          "evidence": (fz.get("aliases") or {}).get("evidence")}
    else:
        zal = list((fe.get("aliases") or {}).get("value") or [])
        title = e.get("title") or (fe.get("name") or {}).get("value") or ""
        short = title.split("·")[-1].strip()
        if short and short not in zal:
            zal.append(short)
        if zal:
            res["aliases"] = {"value": zal, "source_url": e.get("source_url"),
                              "evidence": (fe.get("aliases") or {}).get("evidence")}
    return res


def load_dyn(slug):
    p = os.path.join(DYN_DIR, "%s.jsonl" % slug)
    items = {}
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            items.setdefault(r.get("field"), []).append(r)
    pe = os.path.join(DYN_DIR, "%s_eval.jsonl" % slug)
    if os.path.exists(pe):  # 空文件也视为已判定，避免回退到未过滤的原始抽取
        ev = []
        for line in open(pe, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                ev.append(json.loads(line))
            except Exception:
                continue
        items["public_evaluations"] = ev
    pm = os.path.join(DYN_DIR, "%s_mv_ok.jsonl" % slug)
    if os.path.exists(pm) and os.path.getsize(pm) > 0:
        mv = []
        for line in open(pm, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                mv.append(json.loads(line))
            except Exception:
                continue
        items["main_viewpoints"] = mv
    return items


THR = ("public_schedules", "major_events", "recent_activities")

FUT = ("将", "拟", "计划", "预计", "预定", "即将", "有望", "可能", "有机会", "安排",
       "will", "scheduled", "expected", "plan to", "plans to", "upcoming", "set to",
       "may ", "could ", "ahead of")


def parse_date(s):
    m = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(s))
    if m:
        return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"(20\d{2})[-/.年](\d{1,2})", str(s))
    if m:
        return "%04d-%02d" % (int(m.group(1)), int(m.group(2)))
    return ""


def filter_schedules(dyn):
    keep = []
    for r in dyn.get("public_schedules", []):
        v = r.get("value") or {}
        txt = (str(v.get("schedule") or "") + " " + str(v.get("evidence") or "")).lower()
        if not any(w in txt for w in FUT):
            continue
        nt = parse_date(v.get("time")) or parse_date(v.get("schedule"))
        nd = str(r.get("date") or "")[:10]
        if len(nt) == 10 and len(nd) == 10 and nt <= nd:
            continue
        keep.append(r)
    if "public_schedules" in dyn:
        dyn["public_schedules"] = keep
    return dyn


def filter_recent(dyn):
    keep = []
    for r in dyn.get("recent_activities", []):
        v = r.get("value") or {}
        t = parse_date(v.get("time"))
        nd = str(r.get("date") or "")[:10]
        if len(t) == 10 and len(nd) == 10:
            try:
                dd = abs((datetime.strptime(t, "%Y-%m-%d") -
                          datetime.strptime(nd, "%Y-%m-%d")).days)
            except Exception:
                dd = 0
            if dd > 30:
                continue
        elif len(t) == 7 and len(nd) == 10:
            dy = abs((int(t[:4]) * 12 + int(t[5:7])) - (int(nd[:4]) * 12 + int(nd[5:7])))
            if dy > 1:
                continue
        keep.append(r)
    if "recent_activities" in dyn:
        dyn["recent_activities"] = keep
    return dyn


SEM = {"major_events": "event_name", "recent_activities": "activity", "public_schedules": "schedule"}


def norm_txt(s, n=18):
    return re.sub(r"[\s\W_]+", "", str(s or "")).lower()[:n]


def dedup_by_text(dyn):
    for k, f in SEM.items():
        seen = set()
        keep = []
        for r in dyn.get(k, []):
            v = r.get("value") or {}
            key = norm_txt(v.get(f))
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            keep.append(r)
        if k in dyn:
            dyn[k] = keep
    return dyn


CALL = ("calls on", "called on", "urges", "urged", "pressures", "pressured", "appeals to",
        "appealed to", "hopes that", "hope that", "hopes for", "is hoped", "wants", "want him",
        "expects him", "demands", "demanded", "asks him", "asked him", "should agree",
        "呼吁", "敦促", "希望", "期待", "要求", "应当", "应该", "盼")


def filter_evals(dyn):
    keep = []
    for r in dyn.get("public_evaluations", []):
        v = r.get("value") or {}
        if not str(v.get("evaluator") or "").strip():
            continue
        if not str(v.get("evaluation") or "").strip():
            continue
        keep.append(r)
    if "public_evaluations" in dyn:
        dyn["public_evaluations"] = keep
    return dyn


def dedup_three(dyn):
    seen = {}
    keep = {}
    for k in THR:
        for r in dyn.get(k, []):
            ev = (r.get("value") or {}).get("evidence") or ""
            key = "".join(str(ev).split())[:45].lower()
            if not key:
                keep.setdefault(k, []).append(r)
                continue
            if key in seen:
                continue
            seen[key] = k
            keep.setdefault(k, []).append(r)
    for k in THR:
        if k in keep:
            dyn[k] = keep[k]
    return dyn


PREFIX = ("俄罗斯", "俄方", "俄", "美国", "美方", "美", "中国", "中方", "乌克兰", "乌方", "乌")


IDENT_EN = ("president", "kremlin chief", "kremlin leader", "russian leader",
            "leader of russia", "head of state", "head of the state", "head of the country",
            "supreme commander", "commander-in-chief")
IDENT_CJK = ("总统", "国家元首", "元首", "最高领导人", "领导人")


def norm_ident(s):
    s = str(s or "").strip()
    low = s.lower()
    if any(k in low for k in IDENT_EN) or any(k in s for k in IDENT_CJK):
        return "HEAD_OF_STATE"
    if "prime minister" in low or any(k in s for k in ("总理", "首相")):
        return "PRIME_MINISTER"
    if any(k in low for k in ("king", "queen", "monarch")) or any(k in s for k in ("国王", "君主")):
        return "MONARCH"
    if "chancellor" in low:
        return "CHANCELLOR"
    if "chairman" in low or any(k in s for k in ("主席",)):
        return "CHAIRMAN"
    if "secretary-general" in low:
        return "SECRETARY_GENERAL"
    for p in PREFIX:
        if s.startswith(p) and len(s) > len(p) + 1:
            return s[len(p):]
    return s


RELAY = ("传达", "援引", "引用", "据报道", "据称", "转述", "根据", "经由",
         "according to", "quoted", "citing", "cited", "instructed", "on behalf",
         "conveyed", "relayed", "was told")


def filter_subject(dyn, aliases):
    for k in ("major_events", "recent_activities"):
        keep = []
        for r in dyn.get(k, []):
            ev = str((r.get("value") or {}).get("evidence") or "")
            low = ev.lower()
            pos, hit = None, ""
            for a in aliases:
                i = low.find(a)
                if i >= 0 and (pos is None or i < pos):
                    pos, hit = i, a
            if pos is None or not hit:
                keep.append(r)
                continue
            tail = ev[pos + len(hit):pos + len(hit) + 2]
            if tail[:1] in ("的", "之") or tail[:2] in ("'s", "’s"):
                continue
            head = ev[max(0, pos - 8):pos]
            if any(w in head for w in RELAY):
                continue
            h10 = ev[max(0, pos - 10):pos].lower()
            if any(w in h10 for w in (" told", " informed", " briefed", " asked", " urged",
                                      "to be told")):
                continue
            h6 = ev[max(0, pos - 6):pos]
            t6 = ev[pos + len(hit):pos + len(hit) + 6]
            if "向" in h6 and any(w in t6 for w in ("汇报", "报告", "通报", "述职", "请示", "介绍")):
                continue
            keep.append(r)
        if k in dyn:
            dyn[k] = keep
    return dyn


GENERIC = ("会见", "会议", "通话", "签署", "出席", "访问", "视察", "举行", "召开",
           "会谈", "讲话", "致辞", "汇报", "发表", "参加", "通行", "the", "and", "with")


def lcs(a, b):
    a, b = str(a or ""), str(b or "")
    best = ""
    for i in range(len(a)):
        for j in range(i + 2, len(a) + 1):
            s = a[i:j]
            if s in b and len(s) > len(best):
                best = s
    return best


def merge_same_day(dyn):
    for k in ("major_events", "recent_activities"):
        out = []
        for r in dyn.get(k, []):
            v = r.get("value") or {}
            day = str(v.get("time") or r.get("date") or "")[:10]
            name = str(v.get("event_name") or v.get("activity") or "")
            hit = False
            for o in out:
                ov = o.get("value") or {}
                oday = str(ov.get("time") or o.get("date") or "")[:10]
                oname = str(ov.get("event_name") or ov.get("activity") or "")
                if not day or day != oday:
                    continue
                sh = lcs(oname, name)
                if len(sh) < 2 or sh in GENERIC:
                    continue
                kk = "role_in_event" if k == "major_events" else "activity"
                a = str(ov.get(kk) or "").strip()
                b = str(v.get(kk) or "").strip()
                if b and b not in a:
                    ov[kk] = (a + "；" + b).strip("；")
                hit = True
                break
            if not hit:
                out.append(r)
        if k in dyn:
            dyn[k] = out
    return dyn


def apply_merged(dyn, slug):
    p = os.path.join(DYN_DIR, "%s_merged.json" % slug)
    if not os.path.exists(p):
        return dyn
    try:
        m = json.load(open(p, encoding="utf-8"))
    except Exception:
        return dyn
    orig = {}
    try:
        picked = [json.loads(x) for x in open(os.path.join(DYN_DIR, "%s.jsonl" % slug), encoding="utf-8")
                  if x.strip()]
        picked = [r for r in picked if r.get("field") in ("major_events", "recent_activities")]
        for i, r in enumerate(picked, 1):
            orig[i] = r
    except Exception:
        orig = {}
    for k in ("major_events", "recent_activities"):
        items = m.get(k) or []
        if not items:
            continue
        recs = []
        for it in items:
            v = dict(it.get("value") or {})
            ids = [int(x) for x in (it.get("ids") or []) if int(x) in orig]
            if not v and ids:
                v = dict(orig[ids[0]].get("value") or {})
            v.pop("evidence", None)
            v.pop("news_id", None)
            if k == "major_events":
                v["event_name"] = it.get("name") or v.get("event_name")
                v["role_in_event"] = it.get("desc") or v.get("role_in_event")
            else:
                v["activity"] = it.get("name") or v.get("activity")
            if ids:
                for kk in ("location", "organization", "notes"):
                    if not v.get(kk):
                        for i in ids:
                            x = (orig[i].get("value") or {}).get(kk)
                            if x:
                                v[kk] = x
                                break
            v["time"] = it.get("time") or v.get("time") or v.get("time_range")
            urls = [u for u in (it.get("source_urls") or []) if u]
            recs.append({"value": v, "time": v.get("time"), "source_url": urls[0] if urls else None})
        dyn[k] = recs
    return dyn


def merge_dyn(fields, dyn, slug=None):
    dyn = apply_merged(dyn, slug)
    for k in DYNAMIC_FIELDS:
        recs = dyn.get(k, [])
        vals = []
        seen = set()
        for r in recs:
            v = dict(r.get("value") or {})
            v["time"] = v.get("time") or r.get("time")
            v["source_url"] = r.get("source_url")
            v = normalize(k, v)
            if not any(vv for kk, vv in v.items() if kk != "source_url"):
                continue
            key = json.dumps({kk: vv for kk, vv in v.items() if kk != "source_url"},
                             ensure_ascii=False, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            vals.append(v)
        urls = sorted({r.get("source_url") for r in recs if r.get("source_url")})
        fields[k] = {"value": vals if vals else None,
                     "source_url": None,
                     "evidence": "news" if vals else None}


MONTHS = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
          "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
          "december": 12}
SINGLE_VALUE_FIELDS = ["name", "gender", "birth_date", "native_place", "birth_place",
                       "nationality", "ethnicity", "religion", "ideology", "identity_occupation"]
STR_LIST_FIELDS = ["aliases"]
OBJ_LIST_FIELDS = ["public_evaluations", "major_events", "social_relations", "main_viewpoints",
                   "occupation_experiences", "education_experiences", "recent_activities",
                   "public_schedules", "awards_works"]


def dot_date(s):
    if not isinstance(s, str):
        return s
    t = s.strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", t)
    if m:
        return "%s.%s.%s" % m.groups()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})[T ]", t)
    if m:
        return "%s.%s.%s" % m.groups()
    m = re.match(r"^(\d{4})年(\d{1,2})月(\d{1,2})日?$", t)
    if m:
        return "%s.%02d.%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(\d{4})年(\d{1,2})月(底|初)?$", t)
    if m:
        return "%s.%02d" % (m.group(1), int(m.group(2)))
    m = re.match(r"^(\d{4})年$", t)
    if m:
        return m.group(1)
    m = re.match(r"^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})$", t)
    if m and m.group(1).lower() in MONTHS:
        return "%s.%02d.%02d" % (m.group(3), MONTHS[m.group(1).lower()], int(m.group(2)))
    m = re.match(r"^([A-Za-z]+)\s+(\d{4})$", t)
    if m and m.group(1).lower() in MONTHS:
        return "%s.%02d" % (m.group(2), MONTHS[m.group(1).lower()])
    return t


def dot_range(s):
    if not isinstance(s, str):
        return s
    t = s.strip()
    for sep in ("–", "—", "~", "－"):
        t = t.replace(sep, "-")
    t = re.sub(r"(至今|现在)\s*$", "Present", t)
    if t.lower().endswith("present"):
        head = re.sub(r"[-至到]\s*$", "", t[:-7].strip())
        return (dot_date(head) + "-Present") if head else "Present"
    if re.search(r"至|到", t):
        parts = [x.strip() for x in re.split(r"至|到", t) if x.strip()]
        if len(parts) == 2:
            return dot_date(parts[0]) + "-" + dot_date(parts[1])
    return dot_date(t)


KEYS = {
    "education_experiences": ["time_range", "organization_name", "education_level", "enrollment_status",
                              "major_or_field", "concurrent", "notes"],
    "occupation_experiences": ["time_range", "organization_name", "position_title", "concurrent",
                               "organization_type", "notes"],
    "social_relations": ["relation", "full_name", "notes"],
    "awards_works": ["time", "type", "name", "notes"],
    "major_events": ["event_name", "time_range", "role_in_event", "organization", "notes"],
    "recent_activities": ["time", "activity", "location"],
    "public_schedules": ["time", "schedule", "location"],
    "main_viewpoints": ["topic", "viewpoint", "time"],
    "public_evaluations": ["time", "evaluator", "stance", "evaluation"],
}


def normalize(k, v):
    if not isinstance(v, dict):
        return v
    v = dict(v)
    if k in KEYS:
        def _v(x):
            if x is None:
                return None
            s = str(x).strip()
            return None if s in ("", "NA", "N/A", "null", "None", "-") else x
        out = {kk: _v(v.get(kk)) for kk in KEYS[k]}
        if v.get("source_url"):
            out["source_url"] = v["source_url"]
        return out
    if k == "major_events" and v.get("time_range"):
        v.pop("time", None)
    if k == "public_evaluations":
        v.pop("quality", None)
    return v


def fix_times(v):
    if not isinstance(v, dict):
        return v
    out = {}
    for k, x in v.items():
        if k in ("time", "time_range", "date"):
            out[k] = dot_range(x)
        else:
            out[k] = x
    return out


def ref_record(value, url, ev):
    body = value
    if isinstance(body, dict):
        if not ev or ev == "news":
            ev = body.get("evidence")
        body = {k: v for k, v in body.items() if k not in ("evidence", "source_url")}
    if ev == "news":
        ev = None
    return {"value": fix_times(body), "source_url": url, "evidence": ev or None}


def to_reference(fields):
    out = {}
    for k in SINGLE_VALUE_FIELDS:
        o = fields.get(k) or {}
        v = o.get("value")
        if k == "birth_date" and isinstance(v, str):
            v = dot_date(v)
        if k == "gender" and isinstance(v, str) and v.strip().lower() in ("male", "female"):
            v = v.strip().capitalize()
        out[k] = {"value": v, "source_url": o.get("source_url"), "evidence": o.get("evidence")}
    for k in STR_LIST_FIELDS:
        o = fields.get(k) or {}
        v = o.get("value")
        items = []
        if isinstance(v, list):
            for it in v:
                if isinstance(it, dict):
                    lab = it.get("value")
                    rep = it.get("as_reported")
                    ev = "；".join(rep[:8]) if isinstance(rep, list) and rep else None
                    if lab:
                        items.append({"value": lab, "source_url": o.get("source_url"),
                                      "evidence": ev})
                elif it:
                    items.append({"value": it, "source_url": o.get("source_url"),
                                  "evidence": o.get("evidence")})
        elif v:
            items.append({"value": v, "source_url": o.get("source_url"),
                          "evidence": o.get("evidence")})
        out[k] = items
    for k in OBJ_LIST_FIELDS:
        o = fields.get(k) or {}
        v = o.get("value")
        items = []
        if isinstance(v, list):
            for it in v:
                if isinstance(it, dict):
                    items.append(ref_record(dict(it), it.get("source_url") or o.get("source_url"),
                                            it.get("evidence") or o.get("evidence")))
                elif it:
                    items.append(ref_record(it, o.get("source_url"), o.get("evidence")))
        elif v:
            items.append(ref_record(v, o.get("source_url"), o.get("evidence")))
        out[k] = items
    return {k: out.get(k) for k in FIELD_ORDER}


def count_items(fields):
    total = 0
    with_src = 0
    for k in FIELD_ORDER:
        f = fields.get(k)
        seq = f if isinstance(f, list) else [f]
        for it in seq:
            if not isinstance(it, dict) or it.get("value") in (None, "", [], {}):
                continue
            total += 1
            if it.get("source_url"):
                with_src += 1
    return with_src, total


def current_position(fields):
    occ = (fields.get("occupation_experiences") or {}).get("value") or []
    if isinstance(occ, list) and occ:
        for it in occ:
            tr = str(it.get("time_range") or "")
            if any(w in tr for w in ("至今", "今", "present", "Present", "now")):
                return it.get("position_title")
        return occ[-1].get("position_title")
    return None


def build(slug):
    pair = load_wiki(slug)
    if not pair:
        return None
    fields = merge_wiki(pair)
    dyn = load_dyn(slug)
    merge_dyn(fields, dyn, slug)
    position = current_position(fields)
    fields = to_reference(fields)
    urls = set()

    def walk(obj):
        if isinstance(obj, dict):
            u = obj.get("source_url")
            if isinstance(u, str) and u:
                urls.add(u)
            elif isinstance(u, list):
                urls.update([x for x in u if isinstance(x, str) and x])
            for kk, vv in obj.items():
                if kk != "source_url":
                    walk(vv)
        elif isinstance(obj, list):
            for it in obj:
                walk(it)

    walk(fields)
    now = datetime.now().isoformat(timespec="seconds")
    with_source, items = count_items(fields)
    prof = {
        "slug": slug,
        "official_name": (fields.get("name") or {}).get("value") or PEOPLE[slug]["en"],
        "position": position,
        "document_count": sum(len(v) for v in dyn.values()),
        "source_url_count": len(urls),
        "profile_created_at": now,
        "merged_at": now,
        "field_order": FIELD_ORDER,
        "coverage": {"items_with_source": with_source,
                     "items_without_source": items - with_source},
        "fields": fields,
    }
    os.makedirs(PROFILE_DIR, exist_ok=True)
    out = os.path.join(PROFILE_DIR, "%s.json" % slug)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=1)
    print("BUILT %s with=%d docs=%d urls=%d" % (slug, with_source, prof["document_count"], prof["source_url_count"]), flush=True)
    return prof


def main():
    if len(sys.argv) > 1 and sys.argv[1] in PEOPLE:
        build(sys.argv[1])
        print("total=1", flush=True)
        return
    done = []
    for slug in sorted(PEOPLE):
        if os.path.exists(os.path.join(WIKI_DIR, "%s_zh.parsed.json" % slug)) or \
           os.path.exists(os.path.join(WIKI_DIR, "%s_en.parsed.json" % slug)):
            if build(slug):
                done.append(slug)
    print("total=%d" % len(done), flush=True)


if __name__ == "__main__":
    main()
