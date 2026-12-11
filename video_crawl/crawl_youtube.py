#!/usr/bin/env python3
"""YouTube 关键词视频爬取入口。

两种用法：

1) 按人批量（读 people.json，用 keywords.txt 的模板拼关键词）
   python crawl_youtube.py --people ../people.json -n 10 --workers 3
   关键词 = "position official_name + 模板"，结果写入 output/<slug>/

2) 手工给关键词
   python crawl_youtube.py -k "Putin speech" -n 20 -o output/putin
"""
import argparse
import sys
import time
from pathlib import Path

from crawler.config import DEFAULT_PROXY
from crawler.pipeline import crawl_group
from crawler.store import load_people, load_records, load_templates, save_json
from crawler.utils import log

HERE = Path(__file__).resolve().parent


def build_parser():
    ap = argparse.ArgumentParser(description="按关键词爬取 YouTube 视频（yt-dlp，无需 API key）")

    # 关键词来源：二选一
    ap.add_argument("-k", "--keywords", nargs="+", default=None, help="完整关键词，可多个")
    ap.add_argument("--people", default="", help="people.json 路径，给了就按人批量跑")
    ap.add_argument("--templates", default=str(HERE / "keywords.txt"), help="关键词模板 txt，每行一个")
    ap.add_argument("--out-root", default="output", help="people 模式下输出根目录，每人一个 slug 子目录")
    ap.add_argument("--only", nargs="+", default=None, help="people 模式下只跑这些 slug")

    # 抓取控制
    ap.add_argument("-n", "--per-keyword", type=int, default=20, help="每个关键词搜索条数")
    ap.add_argument("-o", "--output", default="output", help="单组模式的输出目录")
    ap.add_argument("--workers", type=int, default=3, help="详情抓取并发")
    ap.add_argument("--sleep-requests", type=float, default=2.0, help="请求间隔秒")
    ap.add_argument("--max-duration", type=int, default=0, help="最长时长秒，0 不限")
    ap.add_argument("--min-duration", type=int, default=0, help="最短时长秒")
    ap.add_argument("--days", type=int, default=0, help="只要最近 N 天发布的")
    ap.add_argument("--require-date", action="store_true", help="有 --days 时丢弃无日期结果")
    ap.add_argument("--sp", default="EgIIBA%3D%3D",
                    help="YouTube 搜索筛选参数，默认 EgIIBA%%3D%%3D（上传日期=本月）；传 none 关闭")

    # 网络
    ap.add_argument("--proxy", default=DEFAULT_PROXY, help="代理，传 none 关闭；默认取 HTTP_PROXY 环境变量")
    ap.add_argument("--cookies", default="", help="cookies.txt 路径")
    ap.add_argument("--player-client", default="android", help="yt-dlp player_client，默认 android")

    # 下载
    ap.add_argument("--download", action="store_true", help="下载视频")
    ap.add_argument("--subs", action="store_true", help="下载字幕")
    ap.add_argument("--sub-langs", default="", help="字幕语言，逗号分隔")
    ap.add_argument("--format", default="b[height<=720]/b/bv*+ba/best", help="下载格式")

    # 其他
    ap.add_argument("--no-full", action="store_true", help="只做搜索结果，不抓详情")
    ap.add_argument("--fresh", action="store_true", help="忽略已见记录，重新抓")
    return ap


def write_all(out_root, people):
    """把各人 videos.json 汇总成一份 all_people_videos.json。"""
    root = Path(out_root)
    rows, total = [], 0
    for p in people:
        recs = load_records(root / p["slug"] / "videos.json")
        total += len(recs)
        rows.append(
            {
                "slug": p["slug"],
                "official_name": p["official_name"],
                "position": p["position"],
                "country": p["country"],
                "video_count": len(recs),
                "videos": recs,
            }
        )
    save_json(
        root / "all_people_videos.json",
        {"person_count": len(rows), "video_count": total, "people": rows},
    )
    log(f"汇总 all_people_videos.json：{len(rows)} 人，共 {total} 条")


def run_people(args):
    people = load_people(args.people)
    templates = load_templates(args.templates)
    if not templates:
        raise SystemExit(f"模板文件为空：{args.templates}")

    if args.only:
        people = [p for p in people if p["slug"] in args.only]
        if not people:
            raise SystemExit(f"--only 没匹配到任何人：{args.only}")

    log(f"people 模式：{len(people)} 人 × {len(templates)} 个模板 = {len(people) * len(templates)} 个关键词")

    total_ok = total_fail = 0
    for i, p in enumerate(people, 1):
        who = f"{p['position'].strip()} {p['official_name']}".strip()
        keywords = [f"{who} {t}" for t in templates]
        tag = f"[{i}/{len(people)} {p['slug']}] "
        log("=" * 20 + " " + tag.strip() + " " + "=" * 20)
        ok, fail = crawl_group(keywords, Path(args.out_root) / p["slug"], args, tag=tag)
        total_ok += ok
        total_fail += fail
        if i < len(people):
            time.sleep(args.sleep_requests * 3)

    log(f"全部完成：{len(people)} 人，共写入 {total_ok} 条，失败 {total_fail} 条")
    write_all(args.out_root, people)
    return 0


def main():
    ap = build_parser()
    args = ap.parse_args()

    if args.proxy.lower() in ("none", "no", ""):
        args.proxy = None

    if args.people:
        return run_people(args)

    if not args.keywords:
        ap.error("需要 -k 关键词，或 --people people.json")

    crawl_group(args.keywords, Path(args.output), args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
