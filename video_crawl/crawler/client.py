from .config import FALLBACK_CLIENTS, PRIMARY_CLIENT


def get_clients(args):
    """按优先级返回要尝试的 player_client 列表。"""
    primary = PRIMARY_CLIENT if args.player_client == "auto" else args.player_client
    clients = [c.strip() for c in str(primary).split(",") if c.strip()]
    for c in FALLBACK_CLIENTS:
        if c not in clients:
            clients.append(c)
    return clients or [PRIMARY_CLIENT]


def base_opts(args, client=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noprogress": True,
        "ignore_no_formats_error": True,
        "socket_timeout": 40,
        "retries": 5,
        "fragment_retries": 5,
        "format": "b[height<=720]/b/worst",
    }
    if getattr(args, "proxy", None):
        opts["proxy"] = args.proxy
    if getattr(args, "cookies", None):
        opts["cookiefile"] = args.cookies
    c = client or args.player_client
    if c and c != "auto":
        opts["extractor_args"] = {"youtube": {"player_client": [c], "lang": ["en"]}}
    if getattr(args, "sleep_requests", None):
        opts["sleep_interval_requests"] = args.sleep_requests
    return opts
