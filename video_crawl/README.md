# video_crawl

基于 yt-dlp 的 YouTube 视频采集工具：先按关键词检索视频元数据，再依次补齐字幕——优先取官方字幕轨，缺失或被禁用的视频用本地 faster-whisper 做 ASR 兜底。

## 流程

1. `crawl_youtube.py`：按人或按关键词搜索视频，抓取详情、过滤、落盘元数据（可选下载视频）。
2. `fetch_subs.py`：对已有字幕轨的视频，抽取英文字幕并归一化（人工轨优先，其次自动轨）。
3. `fetch_subs_api.py`：通过字幕接口补抓英文字幕。
4. `fetch_noen_subs.py`：补抓非英文字幕，并清洗自动轨里的逐词 inline 标签。
5. `asr_transcribe.py`：对作者关闭字幕（TranscriptsDisabled）的视频，下载音频后用 faster-whisper 本地转写，输出 vtt。

## 目录结构

| 路径 | 说明 |
|---|---|
| `crawl_youtube.py` | 命令行入口：解析参数，按人批量或按关键词单跑 |
| `fetch_subs.py` | 抽取并归一化英文字幕轨 |
| `fetch_subs_api.py` | 字幕接口补抓 |
| `fetch_noen_subs.py` | 非英轨补抓与标签清洗 |
| `asr_transcribe.py` | faster-whisper 本地 ASR 兜底 |
| `crawler/` | 爬取内核：config / client / extract / filters / pipeline / download / store / utils |
| `keywords.txt` | 关键词模板，每行一个，不含人名 |
| `people.json` | 目标人物名单：`official_name`、`position`、`country`、`slug` |
| `requirements.txt` | 依赖，核心 + ASR 可选 |
| `output/<slug>/videos.json` | 单人视频记录 |
| `output/<slug>/subs/*.vtt` | 该人物的字幕文件 |

## 环境

```bash
pip install -r requirements.txt
```

- 核心依赖：`yt-dlp`、`youtube-transcript-api`
- ASR 兜底依赖：`faster-whisper`（仅 `asr_transcribe.py` 需要，纯抓取/取字幕可不装）


## 快速开始

### 1. 按人批量抓取

读取 `people.json`，把 `position + official_name` 与 `keywords.txt` 模板拼成关键词，每人一个 slug 目录。

```bash
python crawl_youtube.py \
  --people people.json \
  --templates keywords.txt \
  -n 10 --workers 3 \
  --out-root output
```

只跑其中几个人：加 `--only putin trump`。

### 2. 手工指定关键词

```bash
python crawl_youtube.py \
  -k "Putin speech" "Zelensky address" \
  -n 20 \
  -o output/putin_zelensky
```

### 3. 补齐字幕

```bash
# 英文字幕轨
python fetch_subs.py

# 字幕接口补抓
python fetch_subs_api.py

# 非英轨
python fetch_noen_subs.py

# ASR 兜底（关闭字幕的视频，本地 faster-whisper）
python asr_transcribe.py
```

## 主要参数（crawl_youtube.py）

| 参数 | 默认 | 说明 |
|---|---|---|
| `-k/--keywords` | 空 | 完整关键词，可多个；不给则用 `--people` 模式 |
| `--people` | 空 | people.json 路径，给了就按人批量跑 |
| `--templates` | keywords.txt | 关键词模板文件，每行一个 |
| `--out-root` | output | people 模式下每人一个 slug 子目录 |
| `--only` | 空 | people 模式下只跑指定 slug |
| `-n/--per-keyword` | 20 | 每个关键词取搜索结果前 N 条 |
| `-o/--output` | output | 单组模式输出目录 |
| `--workers` | 3 | 详情抓取并发数 |
| `--sleep-requests` | 2.0 | 请求间隔秒，防限流 |
| `--max-duration` | 0 | 最长时长秒，0 不限 |
| `--min-duration` | 0 | 最短时长秒 |
| `--days` | 0 | 只保留最近 N 天发布 |
| `--require-date` | 关 | 配合 `--days`，丢弃无发布日期的记录 |
| `--proxy` | 取 `HTTP_PROXY` | 代理地址，传 none 关闭 |
| `--cookies` | 空 | cookies.txt 路径，遇到 bot 校验时提供 |
| `--player-client` | android | yt-dlp player_client，可试 ios、mweb 轮换 |
| `--download` | 关 | 下载视频 |
| `--subs` | 关 | 下载字幕 |
| `--sub-langs` | 空 | 字幕语言，逗号分隔 |
| `--format` | b[height<=720]/b/bv*+ba/best | 下载格式 |
| `--no-full` | 关 | 跳过详情抓取，只用搜索结果 |
| `--fresh` | 关 | 忽略去重记录重新抓 |

ASR 脚本参数：`--model`（默认 medium）、`--gpu`（CUDA 序号）、`--only`（仅处理指定 video_id，逗号分隔）、`--limit`、`--keep-audio`（保留音频，默认转写后删除）、`--report`。

## 输出字段（videos.json 每条记录）

| 字段 | 说明 |
|---|---|
| `video_id` | YouTube 视频 ID |
| `keyword` | 命中该条的关键词 |
| `title` | 标题 |
| `description` | 简介全文 |
| `channel` / `channel_id` | 频道名与 ID |
| `upload_date` | 发布日期，YYYY-MM-DD |
| `duration` | 时长秒 |
| `view_count` / `like_count` / `comment_count` | 互动量 |
| `tags` / `categories` | 标签与分类 |
| `language` | 视频语言 |
| `has_subtitle` / `has_auto_caption` | 是否有人工字幕 / 自动字幕 |
| `webpage_url` | 视频页地址 |
| `thumbnail` | 封面图地址 |
| `downloaded` / `local_files` | 下载状态与本地文件 |

## 增量与去重

每个 slug 目录下有自己的 `seen_ids.json`，记录已处理过的 video_id，第二次运行自动跳过；要重抓加 `--fresh`。
