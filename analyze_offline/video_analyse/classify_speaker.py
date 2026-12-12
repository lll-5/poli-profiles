import glob
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_speaker", "profiles.json")
WORKERS = 3

SYS = "你是视频内容分析助手。只输出一个 JSON 对象，不要解释，不要 markdown。"

TPL = """根据下列 YouTube 视频信息，判断这条视频的发言场合类型。

标题：%s
简介：%s
频道：%s
时长：%d 秒

从以下五类中选一个：
- solo_speech：单人正式讲话。全场只有一个人对会场或镜头发言，例如演讲、致辞、签署仪式上的讲话、竞选集会演说。
- press_qa：记者会、新闻发布会、gaggle、答记者问。有记者提问与总统回答交替。
- interview：访谈节目。主持人提问与总统回答交替，一对一或多人对谈。
- news_package：媒体二次剪辑的新闻片。含主播旁白、评论员点评、片段拼接，发言被剪辑。
- unclear：信息不足，无法判断。

再判断两点：
- primary_speaker：唐纳德·特朗普是否为主要发言者（true/false）
- other_speakers：除他之外是否还有别人在说话，比如记者提问、主持人提问、旁白（true/false）

只输出 JSON，格式：
{"type":"solo_speech","primary_speaker":true,"other_speakers":false,"reason":"不超过30字的理由"}"""

MODE = {
    "solo_speech": ("solo", "high"),
    "press_qa": ("qa", "medium"),
    "interview": ("interview", "medium"),
    "news_package": ("news", "low"),
    "unclear": ("unknown", "unknown"),
}

def one(p):
    d = json.load(open(p))
    vid = os.path.basename(p)[:-5]
    q = TPL % (d.get("title") or "", (d.get("description") or "无")[:300],
               d.get("channel") or "", int(d.get("duration") or 0))
    try:
        r = llm.chat([{"role": "system", "content": SYS},
                      {"role": "user", "content": q}], max_tokens=500, temperature=0.0)
        obj = llm.json_of(r["content"]) or {}
    except Exception as e:
        obj = {"type": "unclear", "reason": "调用失败 %s" % str(e)[:60]}
    t = obj.get("type") or "unclear"
    if t not in MODE:
        t = "unclear"
    mode, conf = MODE[t]
    ps = obj.get("primary_speaker")
    if mode == "solo" and ps is False:
        conf = "medium"
    return vid, {
        "video_id": vid,
        "title": d.get("title") or "",
        "channel": d.get("channel") or "",
        "type": t,
        "mode": mode,
        "confidence": conf,
        "primary_speaker": ps,
        "other_speakers": obj.get("other_speakers"),
        "reason": obj.get("reason") or "",
        "opinions": len(d.get("opinions") or []),
    }

def main():
    files = sorted(glob.glob(os.path.join(OUT, "*.json")))
    res = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for vid, row in ex.map(one, files):
            res[vid] = row
            print("%-13s %-11s %-6s ps=%-5s other=%-5s %2d观点  %s" % (
                vid, row["type"], row["confidence"], str(row["primary_speaker"]),
                str(row["other_speakers"]), row["opinions"], row["reason"][:40]), flush=True)

    os.makedirs(os.path.dirname(DST), exist_ok=True)
    json.dump(res, open(DST, "w"), ensure_ascii=False, indent=1)

    from collections import Counter
    c = Counter(r["type"] for r in res.values())
    ops = Counter()
    for r in res.values():
        ops[r["type"]] += r["opinions"]
    print("\n视频:", dict(c))
    print("观点:", dict(ops))
    print("→", DST)

if __name__ == "__main__":
    main()
