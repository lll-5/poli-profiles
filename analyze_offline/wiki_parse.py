import re
from urllib.parse import quote

from config import WIKI_HOSTS


def _txt(h):
    h = re.sub(r"<style[^>]*>.*?</style>", " ", h, flags=re.S)
    h = re.sub(r"<script[^>]*>.*?</script>", " ", h, flags=re.S)
    h = re.sub(r"<sup[^>]*>.*?</sup>", " ", h, flags=re.S)
    h = re.sub(r"<[^>]+>", "", h)
    for a, b in [("&nbsp;", " "), ("&amp;", "&"), ("&quot;", '"'), ("&#160;", " "),
                 ("&lt;", "<"), ("&gt;", ">"), ("&#91;", "["), ("&#93;", "]")]:
        h = h.replace(a, b)
    return re.sub(r"[ \t]+", " ", h).strip()


def parse_html(path):
    raw = open(path, encoding="utf-8", errors="ignore").read()
    ib = {}
    m = re.search(r'<table[^>]*class="[^"]*infobox[^"]*"[^>]*>(.*?)</table>', raw, flags=re.S)
    if m:
        for r in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), flags=re.S):
            cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, flags=re.S)
            if len(cells) >= 2:
                k, v = _txt(cells[0]), _txt(cells[1])
                if k and v and len(k) < 40:
                    ib[k] = v[:300]
    ps = []
    for m in re.finditer(r"<(p|li|h2|h3)[^>]*>(.*?)</\1>", raw, flags=re.S):
        t = _txt(m.group(2))
        if len(t) > 25:
            ps.append(t)
    body = "\n".join(ps) if ps else _txt(raw)
    return ib, body


def page_url(lang, title):
    return "https://%s/wiki/%s" % (WIKI_HOSTS[lang], quote(title.replace(" ", "_")))


def award_subpages(src, lang):
    return ""