import json
import os
import sys
from collections import OrderedDict

from config import DYN_DIR, PEOPLE
from llm import ask_json

SYSTEM = (
    "You consolidate event records extracted from news about one person. All records you receive fall "
    "on the same date. "
    "MERGE only records that describe the SAME OCCASION: the person attends one event and both speaks "
    "and acts there; or at one meeting announces X, orders Y and signs a decree. These become ONE item "
    "with the acts folded into the description. "
    "DELETE exact duplicates. "
    "DO NOT merge different occasions that merely share a date (two separate meetings, a meeting plus a "
    "phone call, a decree plus an unrelated trip). "
    "DO NOT invent facts. Keep every non-duplicate record. "
    "Output one JSON object only."
)

SCHEMA = ('{"items": [{"ids": [1, 2], "kind": "major|recent", "time": "YYYY-MM-DD", '
          '"name": "", "desc": ""}]}')

TEMPLATE = """Person: {name}
Date: {date}

Each line: [id] kind | name | what the person did
Merge same-occasion records, delete duplicates, keep the rest.

{lines}

Output:
{schema}

JSON only."""


def rows_of(slug):
    return [json.loads(x) for x in open(os.path.join(DYN_DIR, "%s.jsonl" % slug), encoding="utf-8")]


def day_of(r):
    v = r["value"]
    tm = str(v.get("time_range") or v.get("time") or r.get("time") or "")
    return tm[:10] if len(tm) >= 10 else "unknown"


def entry(r, gid):
    v = dict(r["value"] or {})
    v.pop("evidence", None)
    v.pop("news_id", None)
    if r["field"] == "major_events":
        name = v.get("event_name") or ""
        desc = v.get("role_in_event") or ""
    else:
        name = v.get("activity") or ""
        desc = ""
    urls = [r["source_url"]] if r.get("source_url") else []
    tm = day_of(r)
    return {"time": tm if tm != "unknown" else (v.get("time_range") or v.get("time") or ""),
            "name": name, "desc": desc, "ids": [gid], "value": v, "source_urls": urls}


def main():
    slug = sys.argv[1] if len(sys.argv) > 1 else "putin"
    rows = rows_of(slug)
    picked = []
    for r in rows:
        if r["field"] in ("major_events", "recent_activities"):
            picked.append(r)
    groups = OrderedDict()
    for i, r in enumerate(picked, 1):
        groups.setdefault(day_of(r), []).append((i, r))

    out = {"major_events": [], "recent_activities": []}
    calls = 0
    for day, grp in groups.items():
        if len(grp) == 1:
            r = grp[0][1]
            out["major_events" if r["field"] == "major_events" else "recent_activities"].append(entry(r, grp[0][0]))
            continue
        lines = []
        for gid, r in grp:
            kind = "major" if r["field"] == "major_events" else "recent"
            nm = r["value"].get("event_name") or r["value"].get("activity") or ""
            ds = r["value"].get("role_in_event") or ""
            lines.append("[%d] %s | %s | %s" % (gid, kind, nm, ds))
        user = TEMPLATE.format(name=PEOPLE[slug]["en"], date=day, lines="\n".join(lines), schema=SCHEMA)
        obj, raw = ask_json(SYSTEM, user, retries=2, temperature=0.1, max_tokens=2600)
        calls += 1
        if not obj or not obj.get("items"):
            for gid, r in grp:
                out["major_events" if r["field"] == "major_events" else "recent_activities"].append(entry(r, gid))
            print("FALLBACK %s n=%d" % (day, len(grp)), flush=True)
            continue
        keep = {}
        for gid, r in grp:
            keep[gid] = r
        for it in obj["items"]:
            ids = [int(x) for x in (it.get("ids") or []) if int(x) in keep]
            if not ids:
                continue
            first = keep[ids[0]]
            kind = "major_events" if (it.get("kind") or "") == "major" else (
                "recent_activities" if (it.get("kind") or "") == "recent" else first["field"])
            urls = []
            for i in ids:
                if keep[i].get("source_url"):
                    urls.append(keep[i]["source_url"])
            v = dict(first["value"] or {})
            v.pop("evidence", None)
            v.pop("news_id", None)
            if kind == "major_events":
                v["event_name"] = it.get("name") or v.get("event_name") or ""
                v["role_in_event"] = it.get("desc") or v.get("role_in_event") or ""
            else:
                v["activity"] = it.get("name") or v.get("activity") or ""
            for kk in ("location", "organization", "notes"):
                if not v.get(kk):
                    for i in ids:
                        x = (keep[i]["value"] or {}).get(kk)
                        if x:
                            v[kk] = x
                            break
            out[kind].append({"time": it.get("time") or day, "name": it.get("name") or "",
                              "desc": it.get("desc") or "", "ids": ids, "value": v,
                              "source_urls": urls})
    p = os.path.join(DYN_DIR, "%s_merged.json" % slug)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("in=%d calls=%d major=%d recent=%d" % (len(picked), calls, len(out["major_events"]),
                                                 len(out["recent_activities"])), flush=True)


if __name__ == "__main__":
    main()
