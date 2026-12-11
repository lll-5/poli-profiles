from datetime import datetime, timedelta


def in_window(rec, args):
    """按 max/min duration 与 --days 判断是否保留。"""
    if args.max_duration and rec.get("duration") and rec["duration"] > args.max_duration:
        return False
    if args.min_duration and rec.get("duration") and rec["duration"] < args.min_duration:
        return False
    if args.days:
        if not rec.get("upload_date"):
            return not args.require_date
        try:
            d = datetime.strptime(rec["upload_date"], "%Y-%m-%d")
        except Exception:
            return not args.require_date
        return d >= datetime.now() - timedelta(days=args.days)
    return True
