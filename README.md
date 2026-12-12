# poli-profiles 

## 目录

```
.
├── app.py                Flask 入口与全部路由
├── config.py             路径、端口、缓存 TTL（PROFILES_DIR / PORT 可用环境变量覆盖）
├── datasource.py         读人员表 + 读全部 profile JSON
├── normalize.py          fields 取值、来源链接、时间区间解析
├── derive.py             亲属分级、立场统计、地点频次、时间线、甘特、六维资料度
├── geocities.py          地名 → 经纬度索引
├── build.py              组装每人一份 payload
├── profile_edits.py      档案在线编辑的覆盖层与历史
├── pick_portrait.py      从视频封面帧里打分挑选头像
├── pick_clips.py         挑选典型音视频片段
├── verify_faces.py       头像人脸核验
├── templates/index.html
├── requirements.txt
├── static/
│   ├── app.js  style.css
│   ├── avatars/          17 张头像，<slug>.jpg
│   ├── frames/           每条音视频对应的封面帧
│   └── vendor/           echarts.min.js / world.json / cities.json
└── data/
    ├── profiles/         17 份画像 JSON + 人员表 README.md
    ├── typical_clips.json
    └── profile_edits.json   运行时自动生成，不必手动创建
```

## 运行

```bash
pip install -r requirements.txt
python app.py
```

## 档案在线编辑

页面右上角「编辑档案」打开抽屉，改**人物档案字段**。改动不写回原 JSON，在 `data/profile_edits.json` 覆盖上：

- `current` 存当前生效值，`history` 逐条记录 before / after / 时间 / 批次
- 原 `profiles/*.json` 始终保持原始数据，删掉 `profile_edits.json` 就等于全部还原
- 撤销是按「批次」整批回退，回退过的记录打 `undone` 标记后跳过，所以连续撤销不会把撤销本身再撤销回去

## 素材生产链路

`pick_portrait.py` 从候选视频的封面帧里按尺寸、正脸姿态、清晰度、亮度、人脸完整度打分，取最高分写入 `static/avatars/`，可选再用 `verify_faces.py` 做一次人脸核验。`pick_clips.py` 负责从原始抓取结果里挑出典型片段，产出 `data/typical_clips.json`。

