# video —— 讲话视频观点、议题与典型片段抽取

对 `video_crawl/output/<person>/subs/` 下的字幕做分析，为每条视频抽出**实质性军事政治观点**并标出起止时间段，再归并议题、抽取关键帧与画面描述，
最终汇总成可挂到画像页面上的典型片段卡片。

## 目录结构

```
video/
├── config.py                # 人物、路径、模型端点、切片与合并参数
├── llm.py                   # 本地大模型调用封装
├── prompts.py               # 观点抽取与说话人判别提示词
├── subs.py                  # VTT 解析：滚动字幕去重 + 按时间装箱成编号切片
├── extract.py               # 单视频：分块 → 抽观点 → 校验 → 跨块去重 → 同类合并 → 映射成秒
├── run.py                   # 批量入口：按视频一个线程串行跑其各块
├── run_all.py               # 批量入口：全局块队列并发
├── issues.py                # 观点归并为议题
├── classify_speaker.py      # 判发言场合类型与说话人归属置信度
├── clips.py                 # 按观点时间段切片完整转写
└── vlm/
    ├── frame.py             # 取流抽帧、VLM 三问画面描述、RapidOCR 画面文字
    ├── batch_frames.py     # 全量抽帧：合并相邻窗口一次下载，批量描述 + OCR
    ├── quality.py          # 关键帧画质检测（清晰度 + 人脸占比，YuNet）
    └── build_clips.py      # 汇总议题、关键帧、转写、元数据 → 前端卡片 payload
```

## 处理流程

```
字幕 VTT
  │ subs.parse_cues      解析 cue，去掉相邻滚动重复
  │ subs.build_slices     按固定时长装箱，每箱一个带起止时间的编号单元
  ▼
编号切片 [1] [2] [3] …
  │ extract._chunks      每 N 个切片一块，块间重叠若干，避免观点被切断
  ▼
分块 → 本地 LLM（11444）
  │ 模型只输出切片编号区间；越界/反向/缺字段丢弃
  ▼
跨块去重 → 相邻同类合并 → 映射成秒
  ▼
out/<video_id>.json（观点 + 时间段）
  ├── issues.py          观点归并议题 → out_issues_v3/<video_id>.json
  ├── clips.py           按观点时间段取整段转写 → out_clips/
  ├── classify_speaker.py 发言场合与说话人归属 → out_speaker/profiles.json
  └── vlm/
        ├── batch_frames.py  取流抽帧 + VLM 描述 + OCR → vlm/frames/<vid>/
        ├── quality.py       画质/人脸检测 → frames/<vid>/quality.json
        └── build_clips.py   汇总 → web_v1/data/typical_clips.json
```

## 运行

先确认输入：`video_crawl/output/<PERSON>/` 下存在 `videos.json` 和 `subs/` 字幕目录。
当前分析人物由环境变量 `PERSON` 指定，默认 `donald_trump`。

### 观点抽取

```bash
# 串行入口
PERSON=putin python run.py
PERSON=putin python run.py -v m7T9Tb-sa3s    # 指定 video_id
PERSON=putin python run.py --force          # 已有结果也重跑

# 全局并发入口
PERSON=putin python run_all.py
PERSON=putin python run_all.py -n 5          # 只跑 5 条
PERSON=putin python run_all.py -w 4          # 并发块数，默认 4，对齐模型 slot
PERSON=putin python run_all.py --force
```

### 议题与辅助环节

```bash
python issues.py                  # 观点归并议题（只补缺失的）
python classify_speaker.py         # 发言场合分类 → out_speaker/profiles.json
python clips.py                   # 片段转写切片 → out_clips/
```

### 关键帧、画质与卡片

```bash
python vlm/batch_frames.py                

python vlm/quality.py                   

python vlm/build_clips.py             
```


## 输出格式

### 观点结果 `out/<video_id>.json`

```json
{
  "video_id": "VD-KP5xTESY",
  "title": "LIVE: Trump holds a press conference...",
  "duration": 5289.0,
  "webpage_url": "https://www.youtube.com/watch?v=VD-KP5xTESY",
  "slice_count": 240,
  "opinion_count": 12,
  "opinions": [
    {
      "id": 1,
      "start": 4401.1,
      "end": 4530.0,
      "start_clock": "01:13:21",
      "end_clock": "01:15:30",
      "seconds": 128.9,
      "category": "外交",
      "topic": "对俄乌停火立场",
      "viewpoint": "他认为停火必须以现有接触线为基础，否则谈判无意义。",
      "quote": "We're going to stop it. It's going to stop.",
      "slice_from": 221,
      "slice_to": 227
    }
  ]
}
```

`start` / `end` 为秒，可直接拼 YouTube 时间戳跳转：
`https://www.youtube.com/watch?v=<id>&t=<start>`。

类别取自 `extract.CATS`：军事、外交、经济、国内政治、安全、其他；模型给出的类别不在表内时归为 `其他`。

### 卡片 payload 

由 `vlm/build_clips.py` 汇总，每条片段包含：视频元数据（标题、频道、日期、时长、来源、链接）、
所属议题与议题核心、观点时间段与秒数、关键帧路径与尺寸、人脸占比、OCR 字幕条/背景板文字、
VLM 场景/人物/在场人员描述等。

### 代表度评分 `score`

`vlm/build_clips.py` 对每条片段算一个 0–1 的代表度评分，每个视频按分数取前 3 条标记 `is_top`（代表作）。
六个因子各自归一到 0–1 后加权求和：

```
score = 0.20*互动量 + 0.10*赞率 + 0.20*发言时长
      + 0.15*清晰度 + 0.20*人脸占比 + 0.15*议题相关度
```

| 因子 | 权重 | 级别 | 计算口径 |
| --- | --- | --- | --- |
| 互动量 engagement | 0.20 | 视频级 | `min(1, log10(播放量+10)/7)`，1000 万播放封顶 |
| 赞率 like_rate | 0.10 | 视频级 | `min(1, (点赞/播放)/0.05)`，5% 赞率封顶 |
| 发言时长 duration | 0.20 | 片段级 | 20–120 秒为 1.0，8–20 秒为 0.6，其余为 0.3 |
| 清晰度 sharpness | 0.15 | 片段级 | 拉普拉斯方差，本视频内按 10/90 分位归一，保底 0.35 |
| 人脸占比 face | 0.20 | 片段级 | YuNet 人脸面积占比，本视频内按 10/90 分位归一，保底 0.3 |
| 议题相关度 relevance | 0.15 | 片段级 | 类别落在主议题表为 1.0，否则 0.55 |

主议题表：军事、安全、外交、经济、移民、贸易、科技、能源。

- 互动量、赞率是视频级信号，同一条视频的所有片段这两项相同；其余四项是片段之间拉开差距的依据。
- 清晰度、人脸占比在本条视频内部做相对归一；缺画质结果时分别兜底 0.9、0.7。
- 输出除 `score` 外，六个分项单独存入 `score_parts`（engagement / like_rate / duration / sharpness / face / relevance）。

## 抽取口径

- 只保留实质性主张：战略判断、军事行动与部署、外交立场、安全威胁、经济制裁与贸易、
  同盟关系、国内政治动员。排除主持人/记者提问本身、寒暄客套、私人闲谈与重复啰嗦。
- **说话人判别**：字幕不标注说话人，靠语法人称判断是否为本人发言。第三人称叙述、
  记者提问、频道口播、第一人称句中出现本人姓名/称谓的，都不计入本人观点；整块为旁白时
  观点置空，由 `brief` 兜住"人物出镜有实声"的短素材，避免被整体丢弃。
- 同一类别、时间段间隔小于阈值且议题相似的相邻观点合并为一条；议题内间隔过长则切成新段。

## 产物目录

均按 `video_id` 命名、多人物结果自然累积。

| 目录 | 产物 |  说明 |
| --- | --- | --- |
| `out/` | 观点抽取原始结果，每视频一个 `<video_id>.json` | `opinions`（观点 + 时间段）、`brief`（无观点时兜底短素材）及播放量、来源类型、归属置信度等元数据 |
| `out_clips/` | 片段逐句转写切片，每视频一个 json | 按观点时间段回 vtt 取整段转写，`clips[]` 含 `opinion_id`、起止时间、逐句 `lines`、`full_text`、`word_count` |
| `out_issues_v3/` | 议题聚类结果| 把细粒度观点归并为议题|
| `out_speaker/` | 发言场合与说话人归属分类 |  仅 `profiles.json`，按 `video_id` 存场合类型、主要发言者是否本人、是否有其他人发言、置信度与理由 |
| `vlm/frames/<vid>/` | 关键帧、VLM 画面描述、OCR、画质 JSON |  帧图 `%02d.jpg`、`meta.json`（画面描述 + OCR）、`quality.json`（清晰度 + 人脸占比） |


