import json
import os
import sys

from config import DYN_DIR, PEOPLE
from llm import ask_json

SYSTEM = (
    "For each numbered line decide whether the stated viewpoint is a position, claim or judgement that "
    "the TARGET PERSON HIMSELF expressed - he said it, announced it, argued it, emphasised it, or it is "
    "explicitly reported as his own view.\n"
    "\n"
    "ACCEPT:\n"
    "- 'Putin said he hopes the Middle East war ends within weeks' - his own stated hope\n"
    "- 'Putin emphasised that any military facility is a legitimate target' - his own claim\n"
    "- 'Putin confirmed the Sarmat system will enter duty this year' - his own announcement\n"
    "\n"
    "REJECT:\n"
    "- 'Ukraine is unwilling to negotiate in Moscow with Putin' - another party's position\n"
    "- 'we hope Putin can be forced to the table' - another party's wish\n"
    "- 'Kellogg argued Putin is trying to outlast Ukraine' - another person's assessment of him\n"
    "- 'Putin is not interested in a ceasefire' - a commentator's characterisation, not his own words\n"
    "- 'Russian aerospace forces conducted a strategic bomber patrol' - a military event, not a viewpoint\n"
    "- 'Trump announced a diesel deal with Putin' - another person's announcement\n"
    "- 'a lawmaker opposed the president's waiver of sanctions against Russia' - a legislator's "
    "stance on a policy that involves him\n"
    "- 'a congressman disputed calling him a humanitarian' - another person's assessment\n"
    "- 'the future of the country will be decided by him and his government' - someone else's "
    "statement about him\n"
    "- 'he is escalating his shadow war against Europe' - a commentator's characterisation\n"
    "- 'Russian aerospace forces conducted a strategic bomber patrol' - a military event, not a viewpoint\n"
    "- 'Trump announced a diesel deal with him' - another person's announcement\n"
    "- any prediction, call, request, sanction argument, or description of what he did\n"
    "\n"
    "Decisive test: who is the speaker? If the evidence shows someone else speaking, deciding, "
    "opposing or assessing, REJECT even when the target's name appears. If the topic is a third "
    "party's stance on an issue, REJECT. When unsure, REJECT.\n"
    "Output one JSON object only."
)

SCHEMA = '{"keep": [1, 4], "reasons": {"2": "another party position"}}'

TEMPLATE = """Target person: {name}

Line format: [n] topic | viewpoint | evidence

{lines}

Which lines are viewpoints expressed by {name} himself?
{schema}

JSON only."""

GROUP = 8


def main():
    slug = sys.argv[1] if len(sys.argv) > 1 else "putin"
    rows = [json.loads(x) for x in open(os.path.join(DYN_DIR, "%s.jsonl" % slug), encoding="utf-8")]
    mv = [r for r in rows if r["field"] == "main_viewpoints"]
    print("candidates=%d" % len(mv), flush=True)
    keep = []
    for gi in range(0, len(mv), GROUP):
        chunk = mv[gi:gi + GROUP]
        lines = []
        for i, r in enumerate(chunk, 1):
            v = r["value"]
            lines.append("[%d] %s | %s | %s" % (i, (v.get("topic") or "")[:50],
                                                (v.get("viewpoint") or "")[:90],
                                                (v.get("evidence") or "")[:90]))
        user = TEMPLATE.format(name=PEOPLE[slug]["en"], lines="\n".join(lines), schema=SCHEMA)
        obj, raw = ask_json(SYSTEM, user, retries=2, temperature=0.0, max_tokens=600)
        if not obj:
            print("FAIL group %d -> keep all" % (gi // GROUP + 1), flush=True)
            keep.extend(chunk)
            continue
        ks = set()
        for x in obj.get("keep") or []:
            try:
                ks.add(int(x))
            except Exception:
                pass
        for i, r in enumerate(chunk, 1):
            if i in ks:
                keep.append(r)
        print("group %d keep=%d/%d" % (gi // GROUP + 1, len([i for i in ks if 1 <= i <= len(chunk)]), len(chunk)), flush=True)

    out = os.path.join(DYN_DIR, "%s_mv_ok.jsonl" % slug)
    with open(out, "w", encoding="utf-8") as f:
        for r in keep:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("kept=%d/%d -> %s" % (len(keep), len(mv), out), flush=True)


if __name__ == "__main__":
    main()
