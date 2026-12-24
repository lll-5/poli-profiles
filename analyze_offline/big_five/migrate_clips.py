#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把旧版 clips 规范化：coverage 统一为 float(0-1)，规则兜底的报错从 viewpoint 挪到 seg_warning。"""
import json
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
rows = []

for line in open(src, encoding="utf-8"):
    line = line.strip()
    if not line:
        continue
    r = json.loads(line)

    cov = r.get("coverage")
    val = None
    if isinstance(cov, (int, float)):
        val = float(cov)
    elif isinstance(cov, str):
        s = cov.strip()
        m = re.match(r"^cov=([\d.]+)$", s)
        if m:
            val = float(m.group(1))
        elif s == "rule":
            val = None
        else:
            try:
                val = float(s)
            except ValueError:
                val = None
    if val is None:
        val = 1.0
    r["coverage"] = round(val, 4)

    if r.get("seg_via") == "rule":
        vp = r.get("viewpoint") or ""
        if vp.startswith("规则切分"):
            r["seg_warning"] = "rule_fallback: " + vp
            r["viewpoint"] = ""
        else:
            r.setdefault("seg_warning", "rule_fallback")
        if r.get("topic") in ("整段", ""):
            r["topic"] = "未命名议题"
    r.setdefault("seg_warning", "")
    rows.append(r)

with open(dst, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print("migrated %d clips -> %s" % (len(rows), dst))
