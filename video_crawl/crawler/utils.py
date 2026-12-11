from datetime import datetime


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def fmt_date(d):
    """yt-dlp 给的是 YYYYMMDD，转成 YYYY-MM-DD。"""
    if not d:
        return None
    if len(d) == 8:
        return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    return d
