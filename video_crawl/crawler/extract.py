"""搜索结果与单条详情的抓取。"""
import time
from datetime import datetime
from urllib.parse import quote_plus

import yt_dlp

from .client import base_opts, get_clients
from .config import DETAIL_ROUNDS, SEARCH_ROUNDS
from .utils import fmt_date, log


def build_search_url(keyword, limit, args):
    """有 sp 参数时走 results 页面（可带上传日期筛选），否则用 ytsearch。

    sp=EgIIBA%3D%3D 上传日期：本月。
    浏览器复制出来常是二次编码 EgIIBA%253D%253D，这里统一解一次再编码。
    """
    sp = (getattr(args, "sp", "") or "").strip()
    if not sp or sp.lower() == "none":
        return f"ytsearch{limit}:{keyword}"
    sp = sp.replace("%25", "%")
    return f"https://www.youtube.com/results?search_query={quote_plus(keyword)}&sp={sp}"


def search_flat(keyword, limit, args):
    #取搜索结果，只要能拿到 id/title 的浅层信息。 
    url = build_search_url(keyword, limit, args)
    rows = []
    err = None
    for attempt in range(SEARCH_ROUNDS):
        for client in get_clients(args):
            opts = base_opts(args, client)
            opts["extract_flat"] = "in_playlist"
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
            except Exception as e:
                err = str(e)
                continue
            if not info:
                err = "empty info"
                continue
            for ent in info.get("entries") or []:
                if not ent or not ent.get("id"):
                    continue
                rows.append(
                    {
                        "video_id": ent.get("id"),
                        "keyword": keyword,
                        "title": ent.get("title"),
                        "channel": ent.get("channel") or ent.get("uploader"),
                        "channel_id": ent.get("channel_id") or ent.get("uploader_id"),
                        "duration": ent.get("duration"),
                        "view_count": ent.get("view_count"),
                        "upload_date": None,
                        "webpage_url": ent.get("url") or f"https://www.youtube.com/watch?v={ent.get('id')}",
                        "thumbnail": (ent.get("thumbnails") or [{}])[-1].get("url"),
                        "source": "search",
                        "crawled_at": datetime.now().isoformat(timespec="seconds"),
                    }
                )
            if rows:
                return rows[:limit]
            err = "0 entries"
        log(f"  搜索重试 {attempt + 1}/{SEARCH_ROUNDS} [{keyword}] {str(err)[:50]}")
        time.sleep(5 + attempt * 5)
    log(f"搜索失败 [{keyword}]: {err}")
    return rows


# 正在播 / 待播 / 刚结束正在处理 —— 都要跳过
# was_live（直播回放）是正常点播，保留
LIVE_SKIP = {"is_live", "is_upcoming", "post_live"}
LIVE_ERR_KEYS = ("live event has ended", "premieres in", "this video is a live")


def full_extract(video_id, keyword, args):
    """抓单条 watch 页的完整元数据。返回 (record, error)。
    error 以 skip: 开头表示主动跳过（直播），不是真失败。
    """
    url = f"https://www.youtube.com/watch?v={video_id}"
    err = None
    for attempt in range(DETAIL_ROUNDS):
        for client in get_clients(args):
            opts = base_opts(args, client)
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
            except Exception as e:
                err = str(e)
                if any(k in err.lower() for k in LIVE_ERR_KEYS):
                    return None, f"skip:live_ended"
                continue
            if info:
                status = info.get("live_status")
                if status in LIVE_SKIP:
                    return None, f"skip:{status}"
                return build_record(info, video_id, keyword), None
            err = "empty info"
        time.sleep(3 + attempt * 3)
    return None, err


def build_record(info, video_id, keyword):
    subs = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    return {
        "video_id": video_id,
        "keyword": keyword,
        "title": info.get("title"),
        "description": info.get("description"),
        "channel": info.get("channel") or info.get("uploader"),
        "channel_id": info.get("channel_id") or info.get("uploader_id"),
        "upload_date": fmt_date(info.get("upload_date")),
        "timestamp": info.get("timestamp"),
        "duration": info.get("duration"),
        "view_count": info.get("view_count"),
        "like_count": info.get("like_count"),
        "comment_count": info.get("comment_count"),
        "tags": info.get("tags") or [],
        "categories": info.get("categories") or [],
        "language": info.get("language"),
        "has_subtitle": bool(subs),
        "has_auto_caption": bool(auto),
        "webpage_url": info.get("webpage_url") or f"https://www.youtube.com/watch?v={video_id}",
        "thumbnail": info.get("thumbnail"),
        "source": "watch",
        "crawled_at": datetime.now().isoformat(timespec="seconds"),
    }
