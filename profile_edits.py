import copy
import datetime
import json
import os
import threading

import config

EDIT_FILE = os.path.join(config.BASE_DIR, 'data', 'profile_edits.json')

_LOCK = threading.Lock()
_CACHE = {'sig': None, 'data': None}

SCHEMA = [
    ('name', '姓名', 'scalar', None),
    ('aliases', '别名', 'list', None),
    ('gender', '性别', 'scalar', None),
    ('birth_date', '出生日期', 'scalar', None),
    ('native_place', '籍贯', 'scalar', None),
    ('birth_place', '出生地', 'scalar', None),
    ('nationality', '国籍', 'scalar', None),
    ('ethnicity', '民族', 'scalar', None),
    ('religion', '宗教', 'scalar', None),
    ('identity_occupation', '身份 / 职业', 'list', None),
    ('ideology', '意识形态', 'object', [('label', '标签'), ('description', '描述')]),
    ('main_viewpoints', '主要观点', 'rows', [('topic', '主题'), ('viewpoint', '观点'), ('time', '时间')]),
    ('social_relations', '家庭关系', 'rows', [('relation', '关系'), ('full_name', '姓名'), ('notes', '备注')]),
    ('major_events', '重大事件', 'rows', [('event_name', '事件'), ('time_range', '时间'),
                                          ('role_in_event', '角色'), ('organization', '关联机构')]),
    ('public_evaluations', '舆情评价', 'rows', [('time', '时间'), ('evaluator', '评价方'),
                                                ('stance', '立场'), ('evaluation', '评价')]),
    ('occupation_experiences', '任职经历', 'rows', [('time_range', '时间'), ('organization_name', '机构'),
                                                    ('position_title', '职位'), ('notes', '备注')]),
    ('education_experiences', '教育经历', 'rows', [('time_range', '时间'), ('organization_name', '学校'),
                                                   ('education_level', '学历'), ('major_or_field', '专业'),
                                                   ('notes', '备注')]),
    ('recent_activities', '近期活动', 'rows', [('time', '时间'), ('activity', '活动'), ('location', '地点')]),
    ('public_schedules', '公开日程', 'rows', [('time', '时间'), ('schedule', '日程'), ('location', '地点')]),
    ('awards_works', '奖项 / 作品', 'rows', [('time', '时间'), ('type', '类型'),
                                             ('name', '名称'), ('notes', '备注')]),
]
SCHEMA_BY_KEY = {s[0]: s for s in SCHEMA}
LEAF_KEYS = set()
for _k, _lbl, _kind, _cols in SCHEMA:
    if _kind in ('rows', 'object'):
        LEAF_KEYS.update(c[0] for c in _cols)
    else:
        LEAF_KEYS.add(_k)
SCALAR_KEYS = set(s[0] for s in SCHEMA if s[2] == 'scalar')

def signature():
    try:
        st = os.stat(EDIT_FILE)
    except OSError:
        return 'none'
    return '%d:%d' % (st.st_mtime_ns, st.st_size)

def _blank():
    return {'current': {}, 'history': []}

def _read_file():
    try:
        with open(EDIT_FILE, encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return _blank()
    if not isinstance(d, dict):
        return _blank()
    if not isinstance(d.get('current'), dict):
        d['current'] = {}
    if not isinstance(d.get('history'), list):
        d['history'] = []
    return d

def store():
    sig = signature()
    if _CACHE['sig'] == sig and _CACHE['data'] is not None:
        return _CACHE['data']
    d = _read_file()
    _CACHE.update({'sig': sig, 'data': d})
    return d

def _write(d):
    d['_meta'] = {'version': 1,
                  'updated_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    tmp = '%s.tmp.%d' % (EDIT_FILE, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, EDIT_FILE)
    st = os.stat(EDIT_FILE)
    _CACHE.update({'sig': '%d:%d' % (st.st_mtime_ns, st.st_size), 'data': d})

def _unwrap(x):
    if isinstance(x, dict) and 'value' in x:
        return x['value']
    return x

def _walk(fields, path):
    segs = [s for s in path.split('.') if s != '']
    if not segs:
        return None, None
    cur = fields
    for s in segs[:-1]:
        cur = _unwrap(cur)
        if isinstance(cur, list):
            try:
                cur = cur[int(s)]
            except (IndexError, ValueError):
                return None, None
        elif isinstance(cur, dict):
            if s not in cur:
                return None, None
            cur = cur[s]
        else:
            return None, None
        if cur is None:
            return None, None
    return _unwrap(cur), segs[-1]

def read_value(fields, path):
    cur, last = _walk(fields, path)
    if cur is None:
        return None, False
    if isinstance(cur, list):
        try:
            v = _unwrap(cur[int(last)])
        except (IndexError, ValueError):
            return None, False
        return v, True
    if isinstance(cur, dict):
        if last not in cur:
            return None, False
        return _unwrap(cur[last]), True
    return None, False

def set_path(fields, path, val):
    cur, last = _walk(fields, path)
    if cur is None:
        return False
    if isinstance(cur, list):
        try:
            i = int(last)
            cell = cur[i]
        except (IndexError, ValueError):
            return False
        if isinstance(cell, dict) and 'value' in cell:
            cell['value'] = val
        else:
            cur[i] = val
        return True
    if isinstance(cur, dict):
        if last not in cur:
            return False
        cell = cur[last]
        if isinstance(cell, dict) and 'value' in cell:
            cell['value'] = val
        else:
            cur[last] = val
        return True
    return False

def apply_to(raw, slug):
    over = store()['current'].get(slug) or {}
    if not over:
        return 0
    fields = raw.get('fields')
    if not isinstance(fields, dict):
        return 0
    n = 0
    for path, val in over.items():
        if set_path(fields, path, val):
            n += 1
    return n

def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

def _batch():
    return datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')

def commit(slug, fields, changes):
    if not isinstance(changes, dict) or not changes:
        return []

    clean = {}
    for path, v in changes.items():
        path = str(path)
        last = path.split('.')[-1]
        if last not in LEAF_KEYS and path not in SCALAR_KEYS:
            continue
        old, ok = read_value(fields, path)
        if not ok:
            continue
        if v is None:
            clean[path] = None
        else:
            clean[path] = '' if v is None else str(v)

    if not clean:
        return []

    with _LOCK:
        d = _read_file()
        cur_slot = dict(d['current'].get(slug) or {})
        hist = d['history']
        stamp = _now()
        batch = _batch()
        seq = len(hist)
        changed = []

        for path, v in sorted(clean.items()):
            original, ok = read_value(fields, path)
            if not ok:
                continue
            before = cur_slot.get(path, original)
            if v is None:
                if path not in cur_slot:
                    continue
                cur_slot.pop(path)
                after = original
                act = 'revert'
            else:
                if before == v:
                    continue
                cur_slot[path] = v
                after = v
                act = 'edit'
            seq += 1
            hist.append({'id': 'e%07d' % seq, 'at': stamp, 'batch': batch, 'slug': slug,
                         'path': path, 'before': before, 'after': after, 'action': act})
            changed.append({'path': path, 'before': before, 'after': after, 'action': act})

        if cur_slot:
            d['current'][slug] = cur_slot
        else:
            d['current'].pop(slug, None)
        if changed:
            _write(d)
        return changed

def revert_slug(slug, fields):
    with _LOCK:
        d = _read_file()
        slot = d['current'].pop(slug, None)
        if not slot:
            return []
        hist = d['history']
        stamp = _now()
        batch = _batch()
        seq = len(hist)
        out = []
        for path in sorted(slot):
            original, _ = read_value(fields, path)
            seq += 1
            hist.append({'id': 'e%07d' % seq, 'at': stamp, 'batch': batch, 'slug': slug,
                         'path': path, 'before': slot[path], 'after': original,
                         'action': 'revert_all'})
            out.append({'path': path, 'before': slot[path], 'after': original,
                        'action': 'revert_all'})
        _write(d)
        return out

def _load_fields(slug, fields=None):
    if isinstance(fields, dict):
        return fields
    try:
        with open(os.path.join(config.PROFILES_DIR, slug + '.json'), encoding='utf-8') as f:
            return (json.load(f) or {}).get('fields') or {}
    except (OSError, ValueError):
        return {}

def undo_last(slug, fields=None):
    fields = _load_fields(slug, fields)
    with _LOCK:
        d = _read_file()
        hist = d['history']

        target = None
        for r in reversed(hist):
            if r.get('slug') != slug or r.get('undone'):
                continue
            if r.get('action') not in ('edit', 'revert', 'revert_all'):
                continue
            target = r
            break
        if target is None:
            return []

        key = target.get('batch') or ('at:' + str(target.get('at')))
        group = [r for r in hist
                 if r.get('slug') == slug and not r.get('undone')
                 and r.get('action') in ('edit', 'revert', 'revert_all')
                 and (r.get('batch') or ('at:' + str(r.get('at')))) == key]

        cur = dict(d['current'].get(slug) or {})
        stamp = _now()
        batch = _batch()
        seq = len(hist)
        out = []
        for r in reversed(group):
            path = r.get('path')
            before = r.get('before')
            original, ok = read_value(fields, path)
            if before is None or (ok and before == original):
                cur.pop(path, None)
            else:
                cur[path] = before
            r['undone'] = True
            r['undone_at'] = stamp
            seq += 1
            hist.append({'id': 'e%07d' % seq, 'at': stamp, 'batch': batch, 'slug': slug,
                         'path': path, 'before': r.get('after'), 'after': before,
                         'action': 'undo', 'undo_of': r.get('id')})
            out.append({'path': path, 'before': r.get('after'), 'after': before,
                        'action': 'undo'})

        if cur:
            d['current'][slug] = cur
        else:
            d['current'].pop(slug, None)
        _write(d)
        return out

def history(slug=None, limit=300):
    rows = store()['history']
    if slug is not None:
        rows = [r for r in rows if r.get('slug') == slug]
    return rows[-limit:][::-1]

def stats():
    d = store()
    return {'people': len(d['current']),
            'records': len(d['history']),
            'fields': sum(len(v) for v in d['current'].values()),
            'file': EDIT_FILE,
            'updated_at': (d.get('_meta') or {}).get('updated_at')}

def panel(slug, raw):
    fields = raw.get('fields') or {}
    over = store()['current'].get(slug) or {}
    groups = []
    for key, label, kind, cols in SCHEMA:
        node = fields.get(key)
        if node is None:
            continue
        val = _unwrap(node)
        g = {'key': key, 'label': label, 'kind': kind}
        if kind == 'scalar':
            g['value'] = '' if val is None else str(val)
            g['edited'] = key in over
        elif kind == 'list':
            items = []
            if isinstance(val, list):
                for i, x in enumerate(val):
                    items.append({'idx': i, 'value': '' if _unwrap(x) is None else str(_unwrap(x)),
                                  'edited': ('%s.%d' % (key, i)) in over})
            g['items'] = items
        elif kind == 'object':
            cells = []
            src = val if isinstance(val, dict) else {}
            for ck, clabel in cols:
                cells.append({'col': ck, 'label': clabel,
                              'value': '' if src.get(ck) is None else str(src.get(ck)),
                              'path': '%s.%s' % (key, ck),
                              'edited': ('%s.%s' % (key, ck)) in over})
            g['cells'] = cells
        else:
            items = []
            if isinstance(val, list):
                for i, row in enumerate(val):
                    row = _unwrap(row)
                    row = row if isinstance(row, dict) else {}
                    cells = []
                    for ck, clabel in cols:
                        cells.append({'col': ck, 'label': clabel,
                                      'value': '' if row.get(ck) is None else str(row.get(ck)),
                                      'path': '%s.%d.%s' % (key, i, ck),
                                      'edited': ('%s.%d.%s' % (key, i, ck)) in over})
                    items.append({'idx': i, 'cells': cells})
            g['cols'] = [{'col': c[0], 'label': c[1]} for c in cols]
            g['items'] = items
        groups.append(g)
    return {'slug': slug, 'groups': groups, 'edited': len(over)}

def apply_all(records):
    total = 0
    for r in records:
        raw = r.get('raw')
        if isinstance(raw, dict):
            total += apply_to(raw, r.get('slug'))
    return total
