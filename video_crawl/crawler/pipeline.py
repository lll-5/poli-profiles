"""一组关键词的完整流水线：搜索 → 去重 → 详情 → 过滤 → 落盘（可选下载）。"""
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .download import download_one
from .extract import full_extract, search_flat
from .filters import in_window
from .store import load_records, load_seen, save_records, save_seen
from .utils import log


def crawl_group(keywords, outdir, args, tag=""):
    """跑完一组关键词，结果写 outdir/videos.json。返回 (写入数, 失败数)。"""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    seen_path = outdir / "seen_ids.json"
    seen = set() if args.fresh else load_seen(seen_path)
    json_path = outdir / "videos.json"
    fail_path = outdir / "failures.json"
    records = [] if args.fresh else load_records(json_path)

    log(f"{tag}关键词 {len(keywords)} 个，每个 {args.per_keyword} 条，输出 {outdir}")

    # 1. 搜索
    candidates = []
    for kw in keywords:
        rows = search_flat(kw, args.per_keyword, args)
        log(f"  [{kw}] 搜索到 {len(rows)} 条")
        for r in rows:
            if r["video_id"] not in seen:
                candidates.append(r)
        time.sleep(args.sleep_requests)

    uniq = {}
    for r in candidates:
        uniq.setdefault(r["video_id"], r)
    candidates = list(uniq.values())
    log(f"去重后待抓取 {len(candidates)} 条")

    # 2. 详情
    results, failures = [], []
    skipped = 0
    if args.no_full:
        results = candidates
    else:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futs = {ex.submit(full_extract, r["video_id"], r["keyword"], args): r for r in candidates}
            done = 0
            for f in as_completed(futs):
                base = futs[f]
                rec, err = f.result()
                done += 1
                if rec is None:
                    if err and err.startswith("skip:"):
                        # 直播类，直接丢弃，不写进结果
                        skipped += 1
                        failures.append({"video_id": base["video_id"], "keyword": base["keyword"],
                                         "reason": err[5:]})
                        continue
                    failures.append({"video_id": base["video_id"], "keyword": base["keyword"], "error": err})
                    rec = base
                else:
                    rec["title"] = rec.get("title") or base.get("title")
                    rec["channel"] = rec.get("channel") or base.get("channel")
                results.append(rec)
                if done % 10 == 0:
                    log(f"  详情进度 {done}/{len(candidates)}")
        if skipped:
            log(f"跳过直播类 {skipped} 条")

    # 3. 过滤
    kept = [r for r in results if in_window(r, args)]
    if len(kept) != len(results):
        log(f"时长/日期过滤掉 {len(results) - len(kept)} 条")

    # 4. 落盘（可选下载）
    log(f"开始下载 {len(kept)} 条" if args.download else f"写入 {len(kept)} 条")
    ok = 0
    old_failures = [] if args.fresh else load_records(fail_path)
    for i, rec in enumerate(kept, 1):
        if args.download:
            good, err = download_one(rec, outdir, args)
            rec["downloaded"] = good
            if good:
                ok += 1
            else:
                rec["download_error"] = err
                failures.append({"video_id": rec["video_id"], "stage": "download", "error": err})
            log(f"  下载 {i}/{len(kept)}，成功 {ok} [{rec['video_id']}] {rec.get('title', '')[:40]}")
            time.sleep(args.sleep_requests)
        records.append(rec)
        save_records(json_path, records)
        seen.add(rec["video_id"])
        save_seen(seen_path, seen)

    if failures:
        save_records(fail_path, old_failures + failures)

    save_seen(seen_path, seen)
    log(f"{tag}完成：新增 {len(kept)} 条，失败 {len(failures)} 条")
    return len(kept), len(failures)
