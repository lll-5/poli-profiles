import re


def value_of(item):
    """取 value，兼容裸值写法。"""
    if isinstance(item, dict) and 'value' in item:
        return item['value']
    return item


def url_of(item):
    if isinstance(item, dict):
        return item.get('source_url') or None
    return None


def as_text(node):
    if node is None:
        return ''
    if isinstance(node, str):
        return node.strip()
    if isinstance(node, (int, float)):
        return str(node)
    if isinstance(node, list):
        parts = [as_text(x) for x in node]
        return '; '.join([p for p in parts if p])
    if isinstance(node, dict):
        parts = []
        for k, v in node.items():
            t = as_text(v)
            if t:
                parts.append(t)
        return ' — '.join(parts)
    return str(node)


def scalar(value):
    return as_text(value_of(value)) if isinstance(value, (dict, list)) else as_text(value)


def row_list(field, keys, limit=None):
    out = []
    items = field if isinstance(field, list) else []
    for it in items:
        v = value_of(it)
        if isinstance(v, dict):
            row = {k: as_text(v.get(k)) for k in keys}
        else:
            row = {keys[0]: as_text(v)} if keys else {}
        row['url'] = url_of(it)
        out.append(row)
    if limit:
        out = out[:limit]
    return out


def clean_url(u):
    if not u:
        return None
    u = str(u).strip()
    if not u.lower().startswith(('http://', 'https://')):
        return None
    return u


YEAR = re.compile(r'(\d{4})(?:[.\-/年](\d{1,2}))?')


def ypos(s):
    m = YEAR.search(str(s or ''))
    if not m:
        return None
    y = int(m.group(1))
    mo = int(m.group(2)) if m.group(2) else 1
    return y + (max(1, min(12, mo)) - 1) / 12.0


def time_span(s, now_year=2026.92):
    s = str(s or '')
    if not s:
        return None
    if re.search(r'present|incumbent|current|至今|现在', s, re.I):
        a = ypos(s)
        return None if a is None else (a, now_year)
    parts = re.split(r'\s*[-–—]\s*', s)
    if len(parts) < 2:
        a = ypos(s)
        return None if a is None else (a, a + 0.75)
    a, b = ypos(parts[0]), ypos(parts[-1])
    if a is None:
        return None
    if b is None or b < a:
        b = a + 0.5
    return (a, b)
