# 政要画像离线构建（文本侧）

离线环境下，把 20 个画像字段按来源拆成两条链路：不随时间变化的字段从维基百科页面抽取，随时间变化的字段从新闻库抽取；最后合并成一份结构化画像 JSON。

## 字段划分

共 20 个：

**维基-常量（9 个，抽一次，缺了才补）**

```
name, aliases, gender, birth_date, native_place,
birth_place, nationality, ethnicity, religion
```

**维基-半静态（6 个，维基页面改动后重抽，与旧值比对合并）**

```
identity_occupation, education_experiences, social_relations,
occupation_experiences, awards_works, ideology
```

**新闻-动态（5 个，按天从新闻增量抽取）**

```
public_evaluations, major_events, main_viewpoints,
recent_activities, public_schedules
```

## 目录结构

```
analyse_offline/
├── config.py            # 路径、代理、模型端点、人物名单与别名、字段分组
├── llm.py               # 模型调用封装（chat / ask_json / extract_json）
├── wiki_fetch.py        # 抓维基页面
├── wiki_parse.py        # HTML 解析工具（parse_html / page_url / award_subpages）
├── wiki_extract.py      # 解析 HTML + 调模型抽维基字段（常量 + 半静态）
├── tools/
│   └── news_fetch.py    # 克隆/更新新闻仓库
├── news_extract.py      # 实体匹配 + 句子切片 + 抽动态字段
├── eval_from_dyn.py     # 评价复核：筛掉非品质评价、非具名评价者
├── merge_events.py      # 同日同场合事件归并
├── verify_mv.py         # 观点归属复核
├── build_profile.py     # 合并维基与新闻结果，输出最终画像
└── data/                # 运行数据
    └── wiki_raw/        # 原始 HTML、.meta.json、.parsed.json
```

## 运行顺序

### 1. 维基链路

```bash
python wiki_fetch.py              # 抓取名单内所有人物的中/英文维基页面
python wiki_extract.py all       # 抽取维基字段；单语言单人物见下方用法
```

### 2. 新闻链路

```bash
python tools/news_fetch.py        # 克隆/更新新闻仓库
python news_extract.py all         # 抽动态字段；可选日期口径与指定人物
python eval_from_dyn.py <slug>     # 评价复核
python merge_events.py <slug>      # 事件归并
python verify_mv.py <slug>         # 观点归属复核
```

### 3. 合并出画像

```bash
python build_profile.py            # 批量：对已有维基解析结果的人物逐个构建
python build_profile.py <slug>     # 只构建指定人物
```

## 数据来源

- 静态/半静态：中文、英文维基百科页面，抓取时间见 `data/wiki_raw/*.meta.json`
- 动态：`https://github.com/hellowydwyd/Military-sitrep-kg` 的 `data/raw`
