# 17 人政要画像数据集（含字段级来源链接）

生成时间：2026-11-23

数据来源：`poli_searcher` 20 要素画像管线，语料经 Exa 检索 + Jina 抽取，落盘于 `data/chroma_profile20_batch/<slug>/raw_doc_store.sql`

推理：本地 DeepSeek-V4-Flash（llama-server，CUDA 后端，127.0.0.1:11441）



***

## 一、文件清单



| 文件                    | 人物                  | 职务     | 有源  | 无源 | 大小    |
| --------------------- | ------------------- | ------ | --- | -- | ----- |
| `Xi_Jinping.json`     | Xi Jinping          | 中国国家主席 | 85  | 1  | 37.3K |
| `putin.json`          | Vladimir Putin      | 俄罗斯总统  | 216 | 0  | 88.6K |
| `lee_jae_myung.json`  | Lee Jae-myung       | 韩国总统   | 117 | 1  | 47.8K |
| `takaichi_sanae.json` | Takaichi Sanae      | 日本首相   | 91  | 2  | 36.5K |
| `albanese.json`       | Anthony Albanese    | 澳大利亚总理 | 73  | 0  | 31.0K |
| `carney.json`         | Mark Carney         | 加拿大总理  | 101 | 0  | 41.2K |
| `prabowo.json`        | Prabowo Subianto    | 印尼总统   | 222 | 0  | 93.7K |
| `anwar_ibrahim.json`  | Anwar Ibrahim       | 马来西亚总理 | 97  | 3  | 43.6K |
| `sheinbaum.json`      | Claudia Sheinbaum   | 墨西哥总统  | 144 | 5  | 59.7K |
| `boric.json`          | Gabriel Boric       | 智利总统   | 61  | 0  | 25.1K |
| `fujimori.json`       | Keiko Fujimori      | 秘鲁总统   | 95  | 2  | 41.7K |
| `to_lam.json`         | Tô Lâm              | 越南国家主席 | 88  | 1  | 34.7K |
| `anutin.json`         | Anutin Charnvirakul | 泰国总理   | 96  | 0  | 39.8K |
| `bolkiah.json`        | Hassanal Bolkiah    | 文莱苏丹   | 85  | 1  | 33.7K |
| `marape.json`         | James Marape        | 巴新总理   | 78  | 0  | 37.8K |
| `john_lee.json`       | John Lee Ka-chiu    | 香港特首   | 63  | 1  | 26.1K |
| `trump.json`          | Donald John Trump   | 美国总统   | 89  | 8  | 31.4K |

**合计：1801 条事实带来源链接，25 条无源，覆盖率 98.6%。**



***

## 二、JSON 结构



```
{
  "slug": "putin",
  "official_name": "Vladimir Putin",
  "position": "",
  "document_count": 130,
  "source_url_count": 90,
  "profile_created_at": "2026-11-23 17:28:32",
  "merged_at": "2026-11-23 20:05:00",
  "field_order": ["name", "aliases", ..., "ideology"],
  "coverage": {"items_with_source": 216, "items_without_source": 0},
  "fields": {
    "birth_date": {
      "value": "1952.10.07",
      "source_url": "http://archive.premier.gov.ru/eng/premier/biography.html",
      "evidence": "Date of Birth: 7 October 1952"
    },
    "occupation_experiences": [
      {
        "value": {"time_range": "2012.05.07-Present", "organization_name": "...", "position_title": "..."},
        "source_url": "https://en.wikipedia.org/wiki/Vladimir_Putin",
        "evidence": null
      }
    ],
    "aliases": [
      {"value": "Vladimir Vladimirovich Putin", "source_url": "...", "evidence": "..."}
    ]
  }
}
```

### 三种字段形态



| 形态    | 字段                                                                                                                                                                              | 说明                                                                        |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| 单值    | `name` `gender` `birth_date` `native_place` `birth_place` `nationality` `ethnicity` `religion` `ideology`                                                                       | `{value, source_url, evidence}`                                           |
| 字符串列表 | `aliases` `identity_occupation`                                                                                                                                                 | `[{value, source_url, evidence}, ...]`，逐条带链接                              |
| 对象列表  | `public_evaluations` `major_events` `social_relations` `main_viewpoints` `occupation_experiences` `education_experiences` `recent_activities` `public_schedules` `awards_works` | `[{value: {原有键值}, source_url, evidence}, ...]`，原条目里内嵌的 `source_url` 已提到外层 |

`value` 为空表示语料里确实没有该字段内容，`source_url` 为 `null` 表示找不到出处。两者都不代表数据损坏。



***

## 三、20 个字段中英对照



| 英文键                      | 中文        | 类别 |
| ------------------------ | --------- | -- |
| `name`                   | 姓名        | 档案 |
| `aliases`                | 别名 / 称号   | 档案 |
| `gender`                 | 性别        | 档案 |
| `birth_date`             | 出生日期      | 档案 |
| `native_place`           | 籍贯        | 档案 |
| `birth_place`            | 出生地       | 档案 |
| `nationality`            | 国籍        | 档案 |
| `ethnicity`              | 民族        | 档案 |
| `religion`               | 宗教信仰      | 档案 |
| `public_evaluations`     | 公众评价      | 动态 |
| `identity_occupation`    | 身份 / 职业标签 | 档案 |
| `major_events`           | 重大事件      | 动态 |
| `social_relations`       | 社会关系      | 动态 |
| `main_viewpoints`        | 主要观点      | 动态 |
| `occupation_experiences` | 任职经历      | 动态 |
| `education_experiences`  | 教育经历      | 动态 |
| `recent_activities`      | 近期活动      | 动态 |
| `public_schedules`       | 公开日程      | 动态 |
| `awards_works`           | 获奖与作品     | 动态 |
| `ideology`               | 意识形态      | 动态 |



***

## 四、链接从哪来（两套机制）

**1. 9 个动态字段：模型生成时自带。**

`public_evaluations`、`major_events`、`social_relations`、`main_viewpoints`、`occupation_experiences`、`education_experiences`、`recent_activities`、`public_schedules`、`awards_works` —— 这些字段每条事实的 `source_url` 是模型写画像时就输出的，条目级、100% 覆盖。

**2. 11 个档案字段：事后用本地模型定位补的。**

`name`、`aliases`、`gender`、`birth_date`、`native_place`、`birth_place`、`nationality`、`ethnicity`、`religion`、`identity_occupation`、`ideology` —— 原始模型输出里这些字段是裸值，没有链接（代码里从未强制要求 `source_url`）。补法是把该人物的语料按关键词筛出相关片段（每段带 `[URL: ...]` 标签），交给本地 DeepSeek 判断「这个值出自哪一段」，同时输出一句原文引证。

**防幻觉机制**：模型给出的 URL 必须字面出现在输入片段里，否则整条作废（视为编造）。所有 1801 条链接都过了这道白名单校验。



***

## 五、25 条无源分布



| 人物                         | 无源  | 主要是                                                                        |
| -------------------------- | --- | -------------------------------------------------------------------------- |
| trump                      | 8   | `aliases` 8 条（The Donald / The Don / The Trumpster / Mr. Brexit 等外号，语料无确证） |
| sheinbaum                  | 5   | 别名与身份标签                                                                    |
| anwar\_ibrahim             | 3   | 别名                                                                         |
| takaichi\_sanae / fujimori | 各 2 | 别名                                                                         |
| 其余 6 人                     | 各 1 | 别名或身份标签                                                                    |

基本都是 `aliases`、`identity_occupation` 里语料检索不到的冷门别名。按「宁可空着也不硬挂」的原则保留为 `null`。



***

## 六、使用注意



1. **URL 已去掉&#x20;**`#chunk0`**、**`#chunk1`**&#x20;这类后缀。** 原始语料把长文切块存储，后缀指向块编号；去掉后指向同一页面，直接打开即可看到全文。

2. `evidence`**&#x20;是模型摘出的原文句，不是程序精确截取。** 用于人工核对时有帮助，但个别引证与 `value` 措辞可能不完全一致（例如 `nationality = "Russian"` 对应的引证是 `Nationality: Russia`）。

3. `trump.json`**&#x20;元数据不全。** 他的数据来自早期一次全管线运行（`trump_zhaiyao_local_profile20.json`），没有独立的 store，`document_count` 与 `source_url_count` 为 `null`，语料恢复自该文件内嵌的 200 条检索结果片段。其余 16 人的语料都在 `data/chroma_profile20_batch/` 下。

4. `position`**&#x20;字段全库为空。** 这是原管线的已知缺口，不影响其余 19 个字段。

5. **数据本体到这为止。** 如需表格视图（一人一行、20 列、格内带链接），可以从这些 JSON 直接生成，不必重跑任何模型。