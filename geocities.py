import json
import os
import re

import config

_PATH = os.path.join(config.BASE_DIR, 'static', 'vendor', 'cities.json')
_cache = {'mtime': None, 'city': {}, 'country': {}, 'home': {}}


def _load():
    try:
        mt = os.path.getmtime(_PATH)
    except OSError:
        return _cache
    if _cache['mtime'] == mt:
        return _cache
    with open(_PATH, encoding='utf-8') as f:
        d = json.load(f)
    _cache['city'] = {k.lower(): v for k, v in (d.get('city') or {}).items()}
    _cache['country'] = {k.lower(): v for k, v in (d.get('country') or {}).items()}
    _cache['home'] = d.get('home') or {}
    _cache['mtime'] = mt
    return _cache


def city_of(text):
    if not text:
        return None
    c = _load()
    low = re.sub(r'\s+', ' ', str(text).lower())
    for k in sorted(c['city'], key=len, reverse=True):
        if k in low:
            return c['city'][k]
    return None


def country_of(text):
    if not text:
        return None
    c = _load()
    low = re.sub(r'\s+', ' ', str(text).lower())
    for k in sorted(c['country'], key=len, reverse=True):
        if re.search(r'(?<![a-z])' + re.escape(k) + r'(?![a-z])', low):
            return c['country'][k]
    return None


def geo_of(text):
    co = city_of(text)
    if co:
        return (co[0], co[1], 'city')
    co = country_of(text)
    if co:
        return (co[0], co[1], 'country')
    return None


def home_of(slug):
    return _load()['home'].get(slug)
