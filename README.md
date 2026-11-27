# poli-profiles · 政要画像驾驶舱

把一组结构化人物画像（每人一份 JSON，20 个字段）渲染成一个单页驾驶舱：身份档案、家庭关系环、
任职与教育甘特、活动时间线、舆情立场分布、主要观点与意识形态。

**仓库只含代码，不含人物数据。** 把画像 JSON 放进 `data/profiles/` 后即可运行，文件结构见
[`data/profiles/README.md`](data/profiles/README.md)。


## 快速开始

```bash
pip install -r requirements.txt
python app.py
```

## 目录

```
poli-profiles/
├── app.py            # Flask 入口：/  /api/data  /api/person/<slug>  /health
├── config.py         # 路径与端口（全部可用环境变量覆盖）
├── datasource.py     # 读 data/profiles 下的 JSON 与人员表 README.md
├── normalize.py      # fields{i}.value / source_url 取值、时间区间解析
├── derive.py         # 亲属分级、立场统计、时间线、甘特、任期合并
├── geocities.py      # 地名 → 经纬度索引
├── build.py          # 组装每人一份 payload（按目录 mtime 缓存）
├── templates/index.html
├── static/
│   ├── style.css  app.js
│   └── vendor/       # echarts.min.js / world.json / cities.json
└── data/profiles/    # 画像 JSON + 人员表（格式见同目录 README.md）
```

## 数据格式

见 [`data/profiles/README.md`](data/profiles/README.md)：单份画像 20 个字段、每个字段带
`source_url` 与 `evidence`；列表型字段的每个元素同样带来源，`value` 是嵌套对象。

