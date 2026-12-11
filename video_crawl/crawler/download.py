import time
from pathlib import Path

import yt_dlp

from .client import base_opts, get_clients
from .config import DOWNLOAD_ROUNDS

MEDIA_EXT = (".mp4", ".mkv", ".webm")


def _has_media(vdir):
    if not vdir.exists():
        return []
    files = [p.name for p in vdir.iterdir()]
    return files if any(f.endswith(MEDIA_EXT) for f in files) else []


def _fetch_subtitles(url, vdir, rec, args):
    for client in get_clients(args)[:1]:
        opts = base_opts(args, client)
        opts.update(
            {
                "skip_download": True,
                "outtmpl": str(vdir / "%(id)s.%(ext)s"),
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": args.sub_langs.split(",") if args.sub_langs else ["en", "zh-Hans", "zh"],
                "subtitlesformat": "srt/vtt/best",
            }
        )
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
        except Exception as e:
            rec["subtitle_error"] = str(e)[:120]


def download_one(rec, outdir, args):
    """下载单条视频（可选字幕）。返回 (success, error)。"""
    vdir = Path(outdir) / "media" / rec["video_id"]
    vdir.mkdir(parents=True, exist_ok=True)
    url = rec["webpage_url"]
    err = None

    for attempt in range(DOWNLOAD_ROUNDS):
        for client in get_clients(args):
            opts = base_opts(args, client)
            # 下载阶段必须真正校验格式，去掉只取元数据时才用的宽松选项
            opts.pop("ignore_no_formats_error", None)
            opts.update(
                {
                    "skip_download": False,
                    "outtmpl": str(vdir / "%(id)s.%(ext)s"),
                    "format": args.format,
                    "writeinfojson": False,
                    "merge_output_format": "mp4",
                }
            )
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
                files = _has_media(vdir)
                if files:
                    rec["local_files"] = files
                    rec["download_client"] = client
                    rec["downloaded"] = True
                    err = None
                    break
                err = "no media file produced"
            except Exception as e:
                err = str(e)
                files = _has_media(vdir)
                if files:
                    rec["local_files"] = files
                    rec["download_client"] = client
                    rec["downloaded"] = True
                    err = None
                    break
        if rec.get("downloaded"):
            break
        time.sleep(4 + attempt * 4)

    if args.subs:
        _fetch_subtitles(url, vdir, rec, args)

    files = [p.name for p in vdir.iterdir()] if vdir.exists() else []
    if files:
        rec["local_files"] = files
    if rec.get("downloaded"):
        return True, None
    return False, err
