"""video_crawl 的爬取内核。

模块划分：
    config    默认参数
    utils     日志与时间格式化
    client    yt-dlp 选项构造与 player_client 轮换
    extract   搜索、详情抓取、记录构造
    filters   时长/日期过滤
    download  视频与字幕下载
    store     seen / json 落盘
    pipeline  单组关键词的完整流水线
"""
