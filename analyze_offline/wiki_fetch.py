import json
import os
import time

import requests

from config import WIKI_HOSTS, PROXY, UA, WIKI_DIR, PEOPLE


def api_get(lang, params, timeout=90, tries=3):
    url = "https://" + WIKI_HOSTS[lang] + "/w/api.php"
    proxies = {"http": PROXY, "https": PROXY}
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers={"User-Agent": UA, "Accept-Encoding": "gzip"},
                             proxies=proxies, timeout=timeout)
            if r.status_code in (429, 403, 500, 502, 503):
                last = r
                time.sleep(40 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.exceptions.RequestException as e:
            last = e
            time.sleep(20 * (i + 1))
    if isinstance(last, requests.exceptions.RequestException):
        raise last
    last.raise_for_status()


def resolve_title(lang, title):
    j = api_get(lang, {"action": "query", "list": "search", "srsearch": title,
                       "format": "json", "srlimit": "1"})
    hits = j.get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def fetch_page(lang, title):
    j = api_get(lang, {"action": "parse", "page": title, "format": "json",
                       "prop": "text", "redirects": "1", "formatversion": "2",
                       "disableeditsection": "1"})
    if "error" in j or "parse" not in j:
        return None, j
    return j["parse"]["text"], j


def main():
    os.makedirs(WIKI_DIR, exist_ok=True)
    for slug, meta in PEOPLE.items():
        for lang in ("zh", "en"):
            out = os.path.join(WIKI_DIR, "%s_%s.html" % (slug, lang))
            if meta.get("wiki_%s" % lang) == "-":
                print("skip %s %s (disabled)" % (slug, lang), flush=True)
                continue
            if os.path.exists(out) and os.path.getsize(out) > 1000:
                print("skip %s %s" % (slug, lang), flush=True)
                continue
            title = meta.get("wiki_%s" % lang) or meta[lang]
            html, raw = fetch_page(lang, title)
            if html is not None and ("may refer to" in html[:3000] or "可以指" in html[:3000]
                                     or "消歧义" in html[:3000]):
                print("DISAMBIG %s %s, retry with role" % (slug, lang), flush=True)
                t3 = resolve_title(lang, "%s %s" % (meta[lang], meta.get("role", "")))
                if t3:
                    title = t3
                    html, raw = fetch_page(lang, title)
            if html is None:
                t2 = resolve_title(lang, title)
                if t2:
                    title = t2
                    html, raw = fetch_page(lang, title)
            if html is None:
                print("FAIL %s %s %s %s" % (slug, lang, title, str(raw)[:200]), flush=True)
                continue
            with open(out, "w", encoding="utf-8") as f:
                f.write(html)
            with open(out + ".meta.json", "w", encoding="utf-8") as f:
                json.dump({"slug": slug, "lang": lang, "title": title}, f, ensure_ascii=False)
            print("ok %s %s %s len=%d" % (slug, lang, title, len(html)), flush=True)
            time.sleep(1.0)


if __name__ == "__main__":
    main()
