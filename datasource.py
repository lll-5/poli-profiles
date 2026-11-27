import glob
import json
import os
import re

import config
import normalize as nz


def read_readme_table(path=None):
    path = path or config.README_PATH
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding='utf-8') as f:
        for line in f:
            if not line.strip().startswith('|'):
                continue
            cells = [c.strip().strip('`') for c in line.strip().strip('|').split('|')]
            if len(cells) < 5 or not cells[0].endswith('.json'):
                continue
            slug = cells[0][:-5]
            out[slug] = {
                'file': cells[0],
                'name': cells[1],
                'title_zh': cells[2],
                'with_src': cells[3],
                'without_src': cells[4],
                'size': cells[5] if len(cells) > 5 else '',
            }
    return out


def load_profile(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_all(profiles_dir=None):
    d = profiles_dir or config.PROFILES_DIR
    meta = read_readme_table(os.path.join(d, 'README.md'))
    files = sorted(glob.glob(os.path.join(d, '*.json')))
    order = {}
    for i, slug in enumerate(list(meta.keys())):
        order[slug] = i
    records = []
    for f in files:
        slug = os.path.splitext(os.path.basename(f))[0]
        try:
            raw = load_profile(f)
        except Exception as e: 
            print('[skip]', f, e)
            continue
        records.append({'slug': slug, 'raw': raw, 'meta': meta.get(slug, {})})
    records.sort(key=lambda r: order.get(r['slug'], 999))
    return records


def coverage_of(raw):
    c = raw.get('coverage')
    if isinstance(c, dict):
        w = c.get('with_source', c.get('有源'))
        wo = c.get('without_source', c.get('无源'))
        try:
            return int(w), int(wo)
        except (TypeError, ValueError):
            pass
    if isinstance(c, (list, tuple)) and len(c) >= 2:
        try:
            return int(c[0]), int(c[1])
        except (TypeError, ValueError):
            pass
    return None, None


def count_sources(raw):
    seen = set()
    fields = raw.get('fields') or {}
    for k, node in fields.items():
        stack = [node]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                u = x.get('source_url')
                if isinstance(u, str) and u.startswith('http'):
                    seen.add(u)
                for v in x.values():
                    if isinstance(v, (dict, list)):
                        stack.append(v)
            elif isinstance(x, list):
                stack.extend(x)
    return len(seen)
