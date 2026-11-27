# 数据目录

放画像 JSON，**一个文件一个人**，文件名就是 slug：`xxx.json` 对应 `/api/person/xxx`。


## 文件顶层

单个画像 JSON 的结构：

```
slug             文件名去掉 .json
official_name    英文全名
position         现职字符串，可为空
document_count   文档数，可为 null
source_url_count 去重后的来源链接数，可为 null
profile_created_at, merged_at        生成时间
field_order      20 个字段键的顺序，数组
coverage         {"with_source": 18, "without_source": 2}
fields           20 个字段，键见下
```

`fields` 的 20 个键，顺序即 `field_order`：

```
name, aliases, gender, birth_date, native_place, birth_place, nationality,
ethnicity, religion, public_evaluations, identity_occupation, major_events,
social_relations, main_viewpoints, occupation_experiences, education_experiences,
recent_activities, public_schedules, awards_works, ideology
```

## 字段取值形态


**标量字段**（name / gender / birth_date / native_place / birth_place / nationality / ethnicity / religion）

```json
"gender": {"value": "Male", "source_url": "https://…", "evidence": "…"}
```

**字符串数组**（aliases / identity_occupation）：

```json
"aliases": [{"value": "…", "source_url": "https://…", "evidence": "…"}]
```

**对象数组**（public_evaluations / major_events / social_relations / main_viewpoints /
occupation_experiences / education_experiences / recent_activities / public_schedules /
awards_works）：`value` 本身是对象，对象的键如下

| 字段 | value 的键 |
|---|---|
| `public_evaluations` | `time` `evaluator` `stance` `evaluation` |
| `major_events` | `event_name` `time_range` `role_in_event` `organization` `notes` |
| `social_relations` | `relation` `full_name` `notes` |
| `main_viewpoints` | `topic` `viewpoint` `time` |
| `occupation_experiences` | `position_title` `organization_name` `organization_type` `time_range` `concurrent` `notes` |
| `education_experiences` | `organization_name` `education_level` `major_or_field` `time_range` `notes` |
| `recent_activities` | `time` `activity` `location` |
| `public_schedules` | `time` `schedule` `location` |
| `awards_works` | `name` `time` `type` `notes` |

形态示例：

```json
"public_evaluations": [
  {
    "value": {
      "time": "YYYY.MM",
      "evaluator": "…",
      "stance": "Positive | Negative | Neutral | Mixed",
      "evaluation": "…"
    },
    "source_url": "https://…",
    "evidence": "…"
  }
]
```
