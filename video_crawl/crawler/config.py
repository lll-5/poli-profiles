import os

DEFAULT_PROXY = os.environ.get("HTTP_PROXY", "")

PRIMARY_CLIENT = "android"
FALLBACK_CLIENTS = ("ios", "mweb")

# 搜索失败的轮次与退避
SEARCH_ROUNDS = 4
DETAIL_ROUNDS = 2
DOWNLOAD_ROUNDS = 3
