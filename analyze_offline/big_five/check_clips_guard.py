import collections
import json
import sys

path = sys.argv[1]
rows = []
bad = 0
for i, line in enumerate(open(path, encoding="utf-8"), 1):
    line = line.strip()
    if not line:
        continue
    try:
        rows.append(json.loads(line))
    except ValueError:
        bad += 1
        print("BAD JSON line %d" % i)

fatal = []
if bad:
    fatal.append("坏行 %d" % bad)
if not rows:
    fatal.append("空文件")

print("片段 %d / 帖子 %d" % (len(rows), len({r.get("video_id") for r in rows})))

cov = [r.get("coverage") for r in rows]
covbad = [c for c in cov if not isinstance(c, (int, float)) or not (0 <= c <= 1.01)]
if covbad:
    fatal.append("coverage 非法 %d 条（示例 %r）" % (len(covbad), covbad[:3]))

idxbad = [r for r in rows if not (1 <= (r.get("seg_index") or 0) <= (r.get("seg_total") or 0))]
if idxbad:
    fatal.append("seg_index 非法 %d 条" % len(idxbad))

keys = [(r.get("video_id"), (r.get("quote") or "")[:80]) for r in rows]
dup = [k for k, c in collections.Counter(keys).items() if c > 1]
if dup:
    print("警告：重复片段 %d 个（评分时会自动跳过，不影响正确性）" % len(dup))

emptyq = sum(1 for r in rows if not (r.get("quote") or "").strip())
topics = collections.Counter(r.get("topic") for r in rows)
via = collections.Counter(r.get("seg_via") for r in rows)
placeholder = sum(v for k, v in topics.items() if k in ("未命名议题", "整段", "整帖"))

print("seg_via: %s" % dict(via))
print("空 quote: %d" % emptyq)
print("占位 topic: %d" % placeholder)
print("规则兜底段: %d" % via.get("rule", 0))
print("coverage 范围: %.2f ~ %.2f" % (min(cov), max(cov)))

if fatal:
    print("GUARD FAIL: " + "; ".join(fatal))
    sys.exit(1)
print("GUARD OK")
