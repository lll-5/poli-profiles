"""Rebuild public_evaluations from the raw extraction in <slug>.jsonl, via batched 70B judging."""
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from config import DYN_DIR, PEOPLE
from llm import ask_json

SYSTEM = """You audit news lines about ONE target person. Judge every numbered line independently.

Step 1 - subject: who states the judgement. object: who or what is judged.
Step 2 - if object is NOT the target person himself, label is THIRD.
Step 3 - otherwise choose exactly ONE label:
JUDGE_HIM  a judgement of the target AS A MAN: his character, temperament, competence, credibility,
           intelligence, record, standing or public support. Test: delete the incident, deal, meeting
           or delivery from the sentence - if a statement about what kind of man he is remains, it is
           JUDGE_HIM ('a strong leader', 'untrustworthy', 'a visionary', 'has no strategy', 'shows weakness').
ACT        it reports what he or others DID: ordered, agreed, welcomed, met, signed, thanked, requested,
           delivered, struck, killed, warned, briefed, attended.
POLICY     it judges a policy, decision, deal, sanction, war, economy or their effect.
STATE      the judged subject is his country, government, army, regime or economy, not the man.
CALL       a wish, hope, demand, request, appeal or prediction about what he should do.
PROC       procedural or logistical talk: talks, summits, ceasefires, venues, schedules.
Step 4 - core: only if JUDGE_HIM, the judgement in at most 8 English words; otherwise "".

Return {"results":[{"i":1,"subject":"","object":"","label":"","core":""}]} with one entry per numbered
line, in the same order and numbering, and nothing else."""

TEMPLATE = """Target: {name} — judge only this person himself, not his country, army, government or cabinet.

{lines}

JSON only."""


def build_user(name, chunk):
    lines = []
    for k, rec in enumerate(chunk, 1):
        v = rec.get("value") or {}
        ev = str(v.get("evidence") or v.get("evaluation") or "").replace("\n", " ")[:110]
        lines.append("%d | %s | %s | %s" % (k, v.get("evaluator") or "",
                                            v.get("evaluation") or "", ev))
    return TEMPLATE.format(name=name, lines="\n".join(lines))


def run_batch(args):
    name, chunk = args
    obj, raw = ask_json(SYSTEM, build_user(name, chunk), retries=1,
                        temperature=0.0, max_tokens=1800)
    got = {}
    if isinstance(obj, dict) and isinstance(obj.get("results"), list):
        for it in obj["results"]:
            try:
                got[int(it.get("i"))] = it
            except Exception:
                pass
    return chunk, got


def main():
    slug = sys.argv[1]
    name = PEOPLE[slug]["en"]
    src = os.path.join(DYN_DIR, "%s.jsonl" % slug)
    rows = []
    for line in open(src, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("field") == "public_evaluations":
            rows.append(r)
    bs = int(os.environ.get("BATCH") or 6)
    nw = int(os.environ.get("WORKERS") or 4)
    chunks = [rows[i:i + bs] for i in range(0, len(rows), bs)]
    print("candidates=%d batches=%d batch=%d workers=%d" % (len(rows), len(chunks), bs, nw), flush=True)

    results = []
    with ThreadPoolExecutor(max_workers=nw) as ex:
        futs = [ex.submit(run_batch, (name, c)) for c in chunks]
        for i, f in enumerate(futs, 1):
            chunk, got = f.result()
            results.append((chunk, got))
            print("batch %d/%d parsed=%d/%d" % (i, len(chunks), len(got), len(chunk)), flush=True)

    keep, fails, stat, allrows = [], 0, {}, []
    surname = name.split()[-1].lower()
    for chunk, got in results:
        for k, rec in enumerate(chunk, 1):
            it = got.get(k)
            v = rec.get("value") or {}
            if not it:
                fails += 1
                continue
            lab = str(it.get("label") or "").upper()
            core = str(it.get("core") or "").strip()
            obj_s = str(it.get("object") or "")
            if lab == "JUDGE_HIM" and surname and surname not in obj_s.lower():
                lab = "THIRD_GUARD"
                core = ""
            stat[lab] = stat.get(lab, 0) + 1
            allrows.append({"i": k, "evaluator": v.get("evaluator"), "evaluation": v.get("evaluation"),
                            "subject": it.get("subject"), "object": obj_s,
                            "label": lab, "core": core})
            if lab == "JUDGE_HIM" and core:
                rec["_core"] = core
                keep.append(rec)

    print("labels=%s" % json.dumps(stat, ensure_ascii=False), flush=True)
    with open(os.path.join(DYN_DIR, "%s_eval_all.jsonl" % slug), "w", encoding="utf-8") as f:
        for x in allrows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    dst = os.path.join(DYN_DIR, "%s_eval.jsonl" % slug)
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        shutil.copy(dst, dst + ".bak.qa")
    with open(dst, "w", encoding="utf-8") as f:
        for r in keep:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("kept=%d/%d fails=%d" % (len(keep), len(rows), fails), flush=True)
    for r in keep:
        v = r["value"]
        print("  [%s] %s | %s" % (r["_core"], v.get("evaluator"), str(v.get("evaluation"))[:70]), flush=True)


if __name__ == "__main__":
    main()