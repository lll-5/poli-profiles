import glob
import json
import os
import re
import sys

from config import NEWS_CLONE, DYN_DIR, PEOPLE, DYNAMIC_FIELDS
from llm import ask_json

SPLIT = re.compile(r"(?<=[。！？!?；;])\s*|\n+")
CJK = re.compile(r"[\u4e00-\u9fff]")

SCHEMA = """{
 "public_evaluations": [{"time": "", "evaluator": "", "stance": "Positive|Negative|Neutral|Mixed", "evaluation": "", "news_id": 1, "evidence": ""}],
 "major_events": [{"event_name": "", "time_range": "", "role_in_event": "", "organization": "", "notes": "", "news_id": 1, "evidence": ""}],
 "main_viewpoints": [{"topic": "", "viewpoint": "", "time": "", "news_id": 1, "evidence": ""}],
 "recent_activities": [{"time": "", "activity": "", "location": "", "news_id": 1, "evidence": ""}],
 "public_schedules": [{"time": "", "schedule": "", "location": "", "news_id": 1, "evidence": ""}]
}"""

SYSTEM = ("You extract dynamic facts about one specified person from news snippets. "
          "Output one JSON object only, no prose, no markdown. "
          "Only extract facts in which the person is the actor or the object of an explicit evaluation. "
          "Skip stories where the person is merely mentioned in passing. "
          "stance must be exactly one of Positive/Negative/Neutral/Mixed and only when an evaluation is explicit. "
          "Every item needs news_id and evidence: a verbatim span (<=90 chars) copied from the snippet. "
          "Use [] for categories with nothing to extract. Never invent.\n"
          "public_evaluations definition: an explicit judgement of the PERSON HIMSELF by a named party - "
          "his character (a strong leader, untrustworthy, weak, paranoid, a visionary), his competence and "
          "performance (an experienced commander, shows decisiveness, commanded well, handled the crisis "
          "badly, out of his depth), his credibility, his record, his standing or public support (poll "
          "ratings, approval, endorsement). It may be praise, attack, or a characterization of what kind "
          "of operator he is. The judged object must be the man himself, never his country, army, "
          "government, cabinet, party or a policy. "
          "NOT an evaluation: (a) an account of what he or others did ('I asked him to hold fire and he "
          "agreed', 'he ordered a strike'); (b) a judgement of a specific policy, action or its effect "
          "('the sanctions will hurt Russia'); (c) a judgement whose subject is his regime, government, "
          "country or army rather than the man; (d) calls, wishes, hopes, demands, proposals, requests or "
          "predictions ('hopes he will', '希望他与X达成协议'); (e) procedural statements about talks, "
          "summits, deals or ceasefires; (f) a spokesperson relaying his own action; (g) assessing somebody "
          "else ('he called X a genius', 'X shows weakness'). "
          "Hard filter for public_evaluations, apply to every candidate before writing it: 1) name the "
          "evaluator; if there is no named party, skip. 2) name the judged object; it must be the person "
          "himself, otherwise skip. 3) rewrite the line as 'X thinks he is ___' or 'X thinks he did ___ "
          "well / badly'; if neither blank can be filled, skip. 4) if the line only reports an action, a "
          "statement or a plan, skip. At most 3 evaluations per news item. "
          "evaluation is one full sentence in the source language; time is YYYY.MM or YYYY.MM.DD.\n"
          "Field boundaries. Apply in this order. One fact goes into exactly one field, and drop trivia:\n"
          "1) public_schedules = an EXPLICITLY ANNOUNCED thing that has NOT happened yet and is still in "
          "the future relative to the news date: 'will', 'is scheduled to', 'is expected to', 'plans to', "
          "'将于', '计划', '拟'. The time must be a future date or a future expression. If the snippet "
          "describes something already done, or its planned date has already passed, DO NOT record it here. "
          "No open-ended wishes, no 'may / could / might' speculation, no third-party guesswork about what "
          "the person might do. Record time, schedule, location (city + country, e.g. 'New York, USA'; "
          "empty string when the source does not state it).\n"
          "2) major_events = a STRATEGIC or NATION-LEVEL event that has happened and has a name: war, "
          "offensive, ceasefire, treaty signed or withdrawn, summit, election, coup, mobilization, "
          "sanctions decision, mass-casualty incident, diplomatic rupture. The person must have an explicit "
          "role. Record event_name (<=30 chars, no dates inside the name), time_range (YYYY.MM or "
          "YYYY.MM.DD, or YYYY.MM-YYYY.MM for a span), role_in_event (his role, e.g. 'decision maker', "
          "'participant'), organization (the institution involved, e.g. 'Russian Armed Forces'), notes (one "
          "short sentence on what he did and the outcome). EXCLUDE routine government business: regular "
          "meetings, courtesy letters, greetings, condolences, routine reports, single statements, "
          "ceremonial receptions.\n"
          "3) recent_activities = a SUBSTANTIVE official action that has happened: meeting with a foreign "
          "leader or senior official, trip abroad, front-line or disaster-zone inspection, decree or "
          "agreement signed, chairing a security / military-industrial / economic council, major policy "
          "speech. Record time, activity, location (city + country, e.g. 'New York, USA'; empty string "
          "when not stated). EXCLUDE courtesies and filler: congratulation letters, "
          "holiday greetings, condolence messages, briefings merely received, ceremonial receptions, "
          "single-sentence remarks, photo-ops.\n"
          "Subject rule for major_events and recent_activities: the person must be the grammatical "
          "subject or the decision-maker. If the subject is someone else and the person appears only as "
          "an object, a possessor ('Putin's instruction'), or a quoted source ('X conveyed Putin's "
          "instruction', 'X said Putin wants...', 'According to Putin...'), do NOT record it.\n"
          "Attribution rule: when the person speaks or comments about a third party's action "
          "('Putin said that Russian forces took X', 'Putin commented on the losses of the Ukrainian "
          "army'), record ONE entry for the person's own act - the speech, statement or comment at that "
          "venue, with the topic as its content. Do NOT create a separate entry for the third party's "
          "action. The person's utterance is the fact; what was said is its object, not an independent "
          "event of the person. Likewise, if the person ordered or instructed something, record it as "
          "that one order, not as the separate actions of those who carried it out.\n"
          "If a past fact fits both 2 and 3, major_events takes it only when it is strategic or "
          "nation-level; otherwise recent_activities.\n"
          "Never place the same fact in two of these three fields. Do not output near-duplicates: if two "
          "snippets describe the same action on the same date, output it once.\n"
          "If one occasion involves several acts (attends a parade and gives a speech; at one meeting "
          "announces X and orders Y; signs a decree and comments on it), record it as ONE item and put "
          "the combined acts into role_in_event / activity. Never split a single occasion into several "
          "items just because the person spoke and acted separately.\n"
          "Ownership rule for main_viewpoints: record ONLY positions, claims or judgements that the "
          "person HIMSELF stated, announced, argued, emphasised, confirmed or is explicitly reported to "
          "hold. Never record: another party's position on an issue that merely mentions him ('Ukraine "
          "refuses to negotiate in Moscow with him'), another person's wish, call, demand or proposal "
          "about him, another person's assessment or characterisation of him, a military movement or "
          "event, a third party's announcement of a deal with him, or a future prediction. Test the "
          "speaker: if someone else is speaking, deciding or assessing, skip it even when his name "
          "appears.\n"
          "Ownership rule for public_evaluations: the evaluator must be a named party making a quality "
          "judgement about the person himself. Never record: the person evaluating someone else ('he "
          "called X a genius'), a lawmaker's stance on a policy that involves him, a request, wish, "
          "prediction, or a report of what he did. If the judged party is not the person, skip it.")

TEMPLATE = """人物：{name}（{slug}）
身份：{role}
日期：{date}

{snippets}

注意：以下片段中若出现同姓但不同职务的另一个人（例如同名政客、商人、地方官员），请完全跳过，不要把任何事实、评价或活动归到 {name} 名下。

抽取以下五类动态事实，只输出 JSON：
{schema}"""


def build_patterns():
    zh, en = {}, {}
    for slug, meta in PEOPLE.items():
        zh[slug] = [a for a in meta["aliases"] if CJK.search(a)]
        en[slug] = [a for a in meta["aliases"] if not CJK.search(a)]
    return zh, en


ZH, EN = build_patterns()


def matched_slugs(text):
    out = []
    for slug in PEOPLE:
        ok = False
        for a in ZH[slug]:
            if a in text:
                ok = True
                break
        if not ok:
            for a in EN[slug]:
                if re.search(r"\b" + re.escape(a) + r"\b", text) or \
                        (len(a) >= 5 and re.search(r"\b" + re.escape(a.upper()) + r"\b", text)):
                    ok = True
                    break
        if ok:
            out.append(slug)
    return out


def sentences(body):
    return [s.strip() for s in SPLIT.split(body) if s and s.strip()]


def snippet(body, alias_list, limit=900):
    ss = sentences(body)
    idx = []
    for i, s in enumerate(ss):
        for a in alias_list:
            if a in s or (len(a) >= 5 and a.upper() in s):
                idx.append(i)
                break
    if not idx:
        return ""
    keep = set()
    for i in idx:
        for j in (i - 1, i, i + 1):
            if 0 <= j < len(ss):
                keep.add(j)
    out = []
    n = 0
    for j in sorted(keep):
        s = ss[j]
        if n + len(s) > limit:
            break
        out.append(s)
        n += len(s)
    return "".join(out)


def iter_news(only=None):
    src = os.environ.get("NEWS_SRC") or ""
    if src:
        pattern = os.path.join(NEWS_CLONE, "data", "raw", src, "*.jsonl")
    else:
        pattern = os.path.join(NEWS_CLONE, "data", "raw", "*", "*.jsonl")
    files = sorted(glob.glob(pattern))
    for f in files:
        date = os.path.basename(f)[:-6]
        if only and date not in only:
            continue
        try:
            fh = open(f, encoding="utf-8")
        except Exception:
            continue
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                yield date, json.loads(line)
            except Exception:
                continue
        fh.close()


def collect(only=None, max_per_day=None):
    groups = {}
    for date, d in iter_news(only):
        title = d.get("title") or ""
        body = d.get("body") or ""
        text = title + "\n" + body
        slugs = matched_slugs(text)
        if not slugs:
            continue
        for slug in slugs:
            items = groups.setdefault(slug, [])
            s = snippet(body, PEOPLE[slug]["aliases"])
            if not s:
                continue
            items.append({"date": date, "title": title, "url": d.get("url", ""),
                          "time": d.get("publish_time", ""),
                          "source": d.get("source_name") or d.get("source", ""),
                          "window": s})
    for slug in groups:
        groups[slug].sort(key=lambda x: x.get("time") or "")
    return groups


def span(items):
    ds = sorted({it.get("date") for it in items if it.get("date")})
    if not ds:
        return "unknown"
    return ds[0] if len(ds) == 1 else "%s ~ %s" % (ds[0], ds[-1])


def process(slug, items):
    blocks = []
    for i, it in enumerate(items, 1):
        blocks.append("[N%d] %s | %s | %s\n%s" % (i, it["time"][:19], it["source"], it["title"], it["window"]))
    user = TEMPLATE.format(name=PEOPLE[slug]["en"], slug=slug, date=span(items),
                           role=PEOPLE[slug].get("role", ""),
                           snippets="\n\n".join(blocks), schema=SCHEMA)
    obj, raw = ask_json(SYSTEM, user, retries=2, temperature=0.05, max_tokens=4200)
    return obj, raw


def main():
    os.makedirs(DYN_DIR, exist_ok=True)
    only = None
    if len(sys.argv) > 1 and sys.argv[1] != "all":
        only = set(sys.argv[1].split(","))
    only_slug = sys.argv[2] if len(sys.argv) > 2 else None
    groups = collect(only)
    state_path = os.path.join(DYN_DIR, "_state.json")
    state = {}
    if os.path.exists(state_path):
        try:
            state = json.load(open(state_path, encoding="utf-8"))
        except Exception:
            state = {}
    BATCH = 5
    all_batches = []
    for slug, items in sorted(groups.items()):
        if only_slug and slug != only_slug:
            continue
        for bi in range(0, len(items), BATCH):
            all_batches.append((slug, bi, items[bi:bi + BATCH]))
    total = len(all_batches)
    done = 0
    print("groups=%d batches=%d" % (len(groups), total), flush=True)
    for slug, bi, batch in all_batches:
        key = "%s|%d" % (slug, bi)
        if key in state:
            done += 1
            continue
        try:
            obj, raw = process(slug, batch)
        except Exception as e:
            print("ERR %s %s" % (key, e), flush=True)
            continue
        if not obj:
            print("LLM_FAIL %s" % key, flush=True)
            continue
        path = os.path.join(DYN_DIR, "%s.jsonl" % slug)
        with open(path, "a", encoding="utf-8") as f:
            for field in DYNAMIC_FIELDS:
                vals = obj.get(field) or []
                if not isinstance(vals, list):
                    vals = [vals]
                for v in vals:
                    if not isinstance(v, dict):
                        continue
                    if not any(str(v.get(k) or "").strip() for k in v if k != "evidence"):
                        continue
                    ev = str(v.get("evidence") or "").lower()
                    ali = [a.lower() for a in PEOPLE[slug]["aliases"] if len(a) >= 2]
                    if ali and not any(a in ev for a in ali):
                        continue
                    nid = v.pop("news_id", None)
                    k = int(nid) - 1 if str(nid).isdigit() and 1 <= int(nid) <= len(batch) else 0
                    src = batch[k]
                    rec = {"slug": slug, "date": src.get("date") or "", "field": field, "value": v,
                           "time": src["time"], "source_url": src["url"],
                           "news_title": src["title"], "source": src["source"]}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        state[key] = 1
        done += 1
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(state, f)
        if done % 10 == 0:
            print("progress %d/%d" % (done, total), flush=True)
    print("done %d/%d" % (done, total), flush=True)


if __name__ == "__main__":
    main()
